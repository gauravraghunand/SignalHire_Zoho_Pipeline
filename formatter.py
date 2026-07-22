"""
tools/formatter.py — Pure transformation layer.

Converts a raw SignalHire Candidate object into a flat dict of
Zoho CRM API field names → human-readable strings.

No I/O here — only deterministic data transformation.
"""
from __future__ import annotations

import re
from typing import Optional

from src.models.signalhire import (
    Candidate, Certification, Contact, Course, Education,
    Experience, HonorAward, Language, Organization, Patent,
    Project, Publication, Social,
)


# ── Internal helpers ──────────────────────────────────────────────────────────

def _safe(value: Optional[str]) -> str:
    """Return stripped string or empty string if None."""
    return (value or "").strip()


def _year_from_iso(iso: Optional[str]) -> str:
    """Extract 4-digit year from ISO-8601 string like '2015-01-01T00:00:00+00:00'."""
    if not iso:
        return ""
    m = re.match(r"(\d{4})", iso)
    return m.group(1) if m else iso


def _join_nonempty(*parts: Optional[str], sep: str = "  —  ") -> str:
    """Join non-empty, non-None strings with separator."""
    return sep.join(p.strip() for p in parts if p and p.strip())


def _block_join(blocks: list[str]) -> str:
    """Join formatted blocks with a blank line between each."""
    return "\n\n".join(b for b in blocks if b.strip())


# ── Per-field formatters ──────────────────────────────────────────────────────

def _fmt_experience(items: list[Experience]) -> str:
    blocks = []
    for e in items:
        end = "Present" if e.current else (_year_from_iso(e.ended) or "?")
        start = _year_from_iso(e.started) or "?"
        header = f"{_safe(e.position)} @ {_safe(e.company)}  ({start} – {end})"
        lines = [header]
        if e.location:
            lines.append(_safe(e.location))
        if e.summary:
            lines.append(_safe(e.summary))
        if e.industry:
            lines.append(f"Industry: {_safe(e.industry)}")
        blocks.append("\n".join(lines))
    return _block_join(blocks)


def _fmt_education(items: list[Education]) -> str:
    blocks = []
    for e in items:
        degrees = ", ".join(e.degree) if e.degree else ""
        faculty = _safe(e.faculty)
        degree_str = _join_nonempty(degrees, faculty, sep=" in ") if degrees else faculty
        years = f"({e.startedYear} – {e.endedYear})" if e.startedYear else ""
        parts = [p for p in [degree_str, _safe(e.university), years] if p]
        blocks.append("  —  ".join(parts))
    return _block_join(blocks)


def _fmt_certifications(items: list[Certification]) -> str:
    blocks = []
    for c in items:
        lines = [_safe(c.name)]
        if c.license:
            lines[0] += f"  (License: {_safe(c.license)})"
        if c.authority:
            lines.append(f"Issued by: {_safe(c.authority)}")
        blocks.append("\n".join(lines))
    return _block_join(blocks)


def _fmt_publications(items: list[Publication]) -> str:
    blocks = []
    for p in items:
        parts = [_safe(p.name)]
        if p.issue:
            parts.append(_safe(p.issue))
        if p.date:
            parts.append(_safe(p.date))
        header = "  —  ".join(parts)
        lines = [header]
        if p.description and p.description.strip():
            lines.append(_safe(p.description))
        if p.url:
            lines.append(_safe(p.url))
        blocks.append("\n".join(lines))
    return _block_join(blocks)


def _fmt_patents(items: list[Patent]) -> str:
    blocks = []
    for p in items:
        lines = [_safe(p.name)]
        meta_parts = []
        if p.issue:
            meta_parts.append(f"Issue: {_safe(p.issue)}")
        if p.patentNumber:
            meta_parts.append(f"Patent No: {_safe(p.patentNumber)}")
        if p.date:
            meta_parts.append(f"Date: {_safe(p.date)}")
        if meta_parts:
            lines.append("  |  ".join(meta_parts))
        blocks.append("\n".join(lines))
    return _block_join(blocks)


def _fmt_awards(items: list[HonorAward]) -> str:
    blocks = []
    for a in items:
        header_parts = [_safe(a.name)]
        if a.issue:
            header_parts.append(_safe(a.issue))
        date_str = f"  ({_safe(a.date)})" if a.date else ""
        header = "  —  ".join(header_parts) + date_str
        lines = [header]
        if a.description and a.description.strip():
            lines.append(_safe(a.description))
        blocks.append("\n".join(lines))
    return _block_join(blocks)


def _fmt_projects(items: list[Project]) -> str:
    blocks = []
    for p in items:
        start = _safe(p.startDate)
        end = _safe(p.endDate) if p.endDate else "Present"
        date_range = f"  ({start} – {end})" if start else ""
        header = _safe(p.name) + date_range
        lines = [header]
        if p.description and p.description.strip():
            lines.append(_safe(p.description))
        if p.url:
            lines.append(_safe(p.url))
        blocks.append("\n".join(lines))
    return _block_join(blocks)


def _fmt_organizations(items: list[Organization]) -> str:
    blocks = []
    for o in items:
        pos = _safe(o.position) if o.position else "Member"
        start = _safe(o.startDate)
        end = _safe(o.endDate) if o.endDate else "Present"
        date_range = f"  ({start} – {end})" if start else ""
        blocks.append(f"{_safe(o.name)}  —  {pos}{date_range}")
    return _block_join(blocks)


def _fmt_languages(items: list[Language]) -> str:
    lines = []
    for lang in items:
        line = _safe(lang.name)
        if lang.proficiency:
            line += f"  —  {_safe(lang.proficiency)}"
        lines.append(line)
    return "\n".join(lines)


def _fmt_contacts(items: list[Contact]) -> str:
    lines = []
    for c in items:
        type_str = _safe(c.type)
        sub = f" ({_safe(c.subType)})" if c.subType else ""
        rating = f"  [confidence: {_safe(c.rating)}%]" if c.rating else ""
        lines.append(f"{type_str}{sub}: {_safe(c.value)}{rating}")
        if c.info:
            lines.append(f"  ↳ {_safe(c.info)}")
    return "\n".join(lines)


def _fmt_socials(items: list[Social]) -> str:
    lines = []
    for s in items:
        lines.append(f"{_safe(s.type)}: {_safe(s.link)}")
    return "\n".join(lines)


def _fmt_courses(items: list[Course]) -> str:
    return "\n".join(_safe(c.name) for c in items if c.name)


def _fmt_skills(items: list[str]) -> str:
    return ", ".join(s.strip() for s in items if s.strip())


# ── Public entry point ────────────────────────────────────────────────────────

def format_candidate(candidate: Candidate) -> dict[str, str]:
    """
    Transform a SignalHire Candidate into a flat dict of
    {Zoho_CRM_API_field_name: formatted_string_value}.

    All values are strings — never None — so they are safe to POST to Zoho.
    """
    return {
        "Full_Name": _safe(candidate.fullName),
        "Gender": _safe(candidate.gender),
        "Headline": _safe(candidate.headLine),
        "Location": _safe(candidate.locations[0].name) if candidate.locations else "",
        "Photo_URL": _safe(candidate.photo.url) if candidate.photo else "",
        "Profile_UID": _safe(candidate.uid),
        "Summary": _safe(candidate.summary),
        "Skills": _fmt_skills(candidate.skills or []),
        "Experience": _fmt_experience(candidate.experience or []),
        "Education": _fmt_education(candidate.education or []),
        "Certifications": _fmt_certifications(candidate.certification or []),
        "Publications": _fmt_publications(candidate.publication or []),
        "Patents": _fmt_patents(candidate.patent or []),
        "Awards": _fmt_awards(candidate.honorAward or []),
        "Projects": _fmt_projects(candidate.project or []),
        "Courses": _fmt_courses(candidate.course or []),
        "Organizations": _fmt_organizations(candidate.organization or []),
        "Languages": _fmt_languages(candidate.language or []),
        "Contacts": _fmt_contacts(candidate.contacts or []),
        "Socials": _fmt_socials(candidate.social or []),
    }
