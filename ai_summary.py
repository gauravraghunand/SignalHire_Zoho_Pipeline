"""
tools/ai_summary.py — Generate an AI-powered profile snapshot using Claude.

The snapshot is a 2–4 sentence recruiter-lens summary that synthesises
the candidate's role, seniority, stack, notable employers, and standout
credentials into a single scannable field in Zoho CRM.
"""
from __future__ import annotations

import json
import logging
from typing import Optional

import anthropic

from src.config import settings
from src.models.signalhire import Candidate

logger = logging.getLogger(__name__)

_client: Optional[anthropic.AsyncAnthropic] = None


def _get_client() -> anthropic.AsyncAnthropic:
    global _client
    if _client is None:
        _client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
    return _client


_SYSTEM_PROMPT = """\
You are an expert technical recruiter writing ultra-concise candidate snapshots \
for a talent intelligence database. Your snapshots help recruiters instantly \
understand a candidate's professional profile without reading the full record.

Rules:
- Write exactly 2–4 sentences. No more, no less.
- Focus on: current/most-recent role, years of experience, key technical skills \
or domain expertise, notable employers, and standout certifications or publications.
- Be factual — only use information present in the data. Never invent or infer.
- Use third-person, present-tense where possible (e.g. "Senior engineer at X…").
- No filler phrases like "dynamic professional" or "results-driven". Be specific.
- Output only the snapshot text. No labels, preamble, or markdown.
"""

_USER_TEMPLATE = """\
Generate a professional snapshot for this candidate:

{candidate_json}
"""


def _build_compact_payload(candidate: Candidate) -> dict:
    """
    Build a minimal version of the candidate for the prompt —
    reduces token count while preserving the most signal-dense fields.
    """
    # Keep only the most informative fields for the AI
    current_jobs = [
        {
            "position": e.position,
            "company": e.company,
            "started": e.started,
            "current": e.current,
            "industry": e.industry,
        }
        for e in (candidate.experience or [])
        if e.current
    ]
    past_jobs = [
        {"position": e.position, "company": e.company}
        for e in (candidate.experience or [])
        if not e.current
    ][:3]  # Limit to 3 past jobs to save tokens

    certs = [c.name for c in (candidate.certification or [])][:5]
    skills = (candidate.skills or [])[:20]
    education = [
        {
            "degree": e.degree,
            "faculty": e.faculty,
            "university": e.university,
            "endedYear": e.endedYear,
        }
        for e in (candidate.education or [])
    ][:3]

    return {
        "fullName": candidate.fullName,
        "headline": candidate.headLine,
        "location": candidate.locations[0].name if candidate.locations else None,
        "summary": candidate.summary,
        "currentRoles": current_jobs,
        "recentPastRoles": past_jobs,
        "topSkills": skills,
        "education": education,
        "certifications": certs,
        "publications": len(candidate.publication or []),
        "patents": len(candidate.patent or []),
    }


async def generate_ai_snapshot(candidate: Candidate) -> str:
    """
    Call Claude to generate a 2–4 sentence professional snapshot.

    Returns the snapshot string, or a fallback message on error.
    """
    try:
        payload = _build_compact_payload(candidate)
        prompt = _USER_TEMPLATE.format(candidate_json=json.dumps(payload, indent=2))

        client = _get_client()
        message = await client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=300,
            system=_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
        )

        text = ""
        for block in message.content:
            if block.type == "text":
                text = block.text.strip()
                break

        if not text:
            logger.warning("Claude returned empty snapshot for candidate: %s", candidate.fullName)
            return "AI summary unavailable."

        logger.info("AI snapshot generated for %s (%d chars)", candidate.fullName, len(text))
        return text

    except anthropic.APIError as e:
        logger.error("Anthropic API error generating snapshot: %s", e)
        return "AI summary unavailable (API error)."
    except Exception as e:
        logger.error("Unexpected error generating AI snapshot: %s", e, exc_info=True)
        return "AI summary unavailable."
