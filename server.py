"""
server.py — FastMCP server exposing enrichment tools to Claude / MCP clients.

Tools:
  enrich_trigger_record        Manually trigger enrichment for one Zoho record
  enrich_search_and_trigger    Look up a record by Info value then trigger
  enrich_check_status          Check Enrich_Status for a Zoho record
  enrich_get_credits           Check remaining SignalHire credits
  enrich_format_preview        Dry-run formatter — show what would be written to CRM
  enrich_reprocess_failed      Re-trigger all Failed/Error records in batch
"""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Optional

from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.config import settings
from src.models.signalhire import Candidate
from src.tools.ai_summary import generate_ai_snapshot
from src.tools.formatter import format_candidate
from src.tools.signalhire import signalhire_get_credits, signalhire_search
from src.tools.zoho import (
    zoho_list_pending_records,
    zoho_search_by_info,
    zoho_update_record,
)

logger = logging.getLogger(__name__)

# ── MCP server init ───────────────────────────────────────────────────────────

mcp = FastMCP(
    "signalhire_mcp",
    instructions=(
        "This server enriches Zoho CRM 'Enrich' records using the SignalHire API. "
        "SignalHire is asynchronous — triggering enrichment queues the request and "
        "results arrive via a callback webhook (handled separately). "
        "Use enrich_check_status to verify completion after triggering."
    ),
)


# ── Input models ──────────────────────────────────────────────────────────────

class RecordIdInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    record_id: str = Field(
        ...,
        description="Zoho CRM Enrich record ID (e.g. '5294000001234567')",
        min_length=1,
        max_length=64,
    )


class InfoInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    info: str = Field(
        ...,
        description=(
            "Identifier to enrich: LinkedIn URL, email address, phone number "
            "or SignalHire 32-character UID"
        ),
        min_length=3,
        max_length=512,
    )
    without_contacts: bool = Field(
        default=False,
        description=(
            "If True, retrieve profile data only (no emails/phones). "
            "Requires without-contacts credit tier."
        ),
    )


class BatchReprocessInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dry_run: bool = Field(
        default=True,
        description=(
            "If True (default), only list the records that would be reprocessed "
            "without actually triggering SignalHire searches."
        ),
    )
    limit: int = Field(
        default=20,
        description="Maximum number of failed records to reprocess per call",
        ge=1,
        le=100,
    )


class CreditsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    without_contacts: bool = Field(
        default=False,
        description="Check credits for the without-contacts tier instead",
    )


# ── Tools ─────────────────────────────────────────────────────────────────────

@mcp.tool(
    name="enrich_trigger_record",
    annotations={
        "title": "Trigger Enrichment for a Zoho Record by ID",
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": True,
    },
)
async def enrich_trigger_record(params: RecordIdInput) -> str:
    """
    Trigger a SignalHire enrichment search for a specific Zoho Enrich record.

    Fetches the record's Info field from Zoho, marks it as Pending, then submits
    it to SignalHire. Results will arrive asynchronously via the callback webhook
    and be written back to Zoho automatically.

    Use enrich_check_status after 10–60 seconds to verify completion.

    Args:
        params (RecordIdInput):
            - record_id (str): Zoho CRM Enrich record ID

    Returns:
        str: JSON with {"status", "record_id", "signalhire_request_id"} or error
    """
    record = await zoho_update_record.__module__  # just a side-effect-free import check

    # Fetch the record to get its Info field
    try:
        # We search by id — use Zoho's direct GET endpoint
        import httpx
        from src.tools.zoho import _zoho_request
        data = await _zoho_request("GET", f"Enrich/{params.record_id}", params={"fields": "id,Info,Enrich_Status"})
        records = data.get("data", [])
        if not records:
            return json.dumps({"status": "error", "message": f"Record {params.record_id} not found in Zoho"})
        zoho_record = records[0]
    except Exception as exc:
        return json.dumps({"status": "error", "message": f"Failed to fetch Zoho record: {exc}"})

    info = (zoho_record.get("Info") or "").strip()
    if not info:
        return json.dumps({
            "status": "error",
            "message": "Record has no Info value. Set the Info field to a LinkedIn URL, email, or phone first.",
        })

    # Mark pending
    await zoho_update_record(params.record_id, {"Enrich_Status": "Pending"})

    try:
        result = await signalhire_search(info, params.record_id)
        return json.dumps({
            "status": "queued",
            "record_id": params.record_id,
            "info": info,
            "signalhire_request_id": result.get("requestId"),
            "message": "Enrichment queued. Check status in 30–60 seconds.",
        })
    except Exception as exc:
        err_msg = f"SignalHire search failed: {exc}"
        await zoho_update_record(params.record_id, {"Enrich_Status": f"Error: {exc!s:.120}"})
        return json.dumps({"status": "error", "message": err_msg})


@mcp.tool(
    name="enrich_search_and_trigger",
    annotations={
        "title": "Find Zoho Record by Info Value and Trigger Enrichment",
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": True,
    },
)
async def enrich_search_and_trigger(params: InfoInput) -> str:
    """
    Find the Zoho Enrich record whose Info field matches the given identifier,
    then trigger a SignalHire enrichment search for it.

    This combines lookup + trigger in one call — useful when you know the
    LinkedIn URL or email but not the Zoho record ID.

    Args:
        params (InfoInput):
            - info (str): LinkedIn URL, email, phone, or 32-char SignalHire UID
            - without_contacts (bool): Request profile-only (default False)

    Returns:
        str: JSON with {"status", "record_id", "signalhire_request_id"} or error
    """
    record = await zoho_search_by_info(params.info)
    if not record:
        return json.dumps({
            "status": "error",
            "message": (
                f"No Enrich record found with Info='{params.info}'. "
                "Create a new Enrich record in Zoho with this value first."
            ),
        })

    record_id: str = record["id"]
    await zoho_update_record(record_id, {"Enrich_Status": "Pending"})

    try:
        result = await signalhire_search(params.info, record_id, params.without_contacts)
        return json.dumps({
            "status": "queued",
            "record_id": record_id,
            "info": params.info,
            "signalhire_request_id": result.get("requestId"),
            "message": "Enrichment queued. Check status in 30–60 seconds.",
        })
    except Exception as exc:
        await zoho_update_record(record_id, {"Enrich_Status": f"Error: {exc!s:.120}"})
        return json.dumps({"status": "error", "message": str(exc)})


@mcp.tool(
    name="enrich_check_status",
    annotations={
        "title": "Check Enrichment Status of a Zoho Record",
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": True,
    },
)
async def enrich_check_status(params: RecordIdInput) -> str:
    """
    Read the Enrich_Status field (and key enriched fields) for a Zoho record.

    Possible statuses:
      - (blank)            — Not yet processed
      - Pending            — SignalHire search submitted; awaiting callback
      - Success            — Fully enriched; all fields populated
      - Failed: <reason>   — SignalHire returned an error
      - Error: <reason>    — Internal pipeline error
      - Duplicate          — Same identifier queried recently; use existing data

    Args:
        params (RecordIdInput):
            - record_id (str): Zoho CRM Enrich record ID

    Returns:
        str: JSON with record fields including Enrich_Status, Full_Name, Headline
    """
    from src.tools.zoho import _zoho_request
    try:
        data = await _zoho_request(
            "GET",
            f"Enrich/{params.record_id}",
            params={
                "fields": "id,Info,Enrich_Status,Full_Name,Headline,Location,AI_Profile_Snapshot"
            },
        )
        records = data.get("data", [])
        if not records:
            return json.dumps({"status": "error", "message": f"Record {params.record_id} not found"})
        return json.dumps({"status": "ok", "record": records[0]}, ensure_ascii=False)
    except Exception as exc:
        return json.dumps({"status": "error", "message": str(exc)})


@mcp.tool(
    name="enrich_get_credits",
    annotations={
        "title": "Check Remaining SignalHire Credits",
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": True,
    },
)
async def enrich_get_credits(params: CreditsInput) -> str:
    """
    Return the number of remaining SignalHire enrichment credits.

    Args:
        params (CreditsInput):
            - without_contacts (bool): Check without-contacts tier credits (default False)

    Returns:
        str: JSON {"credits": int, "tier": "full"|"without_contacts"}
    """
    try:
        data = await signalhire_get_credits(params.without_contacts)
        tier = "without_contacts" if params.without_contacts else "full"
        return json.dumps({"credits": data.get("credits"), "tier": tier})
    except Exception as exc:
        return json.dumps({"status": "error", "message": str(exc)})


@mcp.tool(
    name="enrich_format_preview",
    annotations={
        "title": "Preview Formatted CRM Fields from Raw SignalHire JSON",
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    },
)
async def enrich_format_preview(candidate_json: str) -> str:
    """
    Dry-run tool: pass raw SignalHire candidate JSON and see exactly what
    would be written into each Zoho CRM field — without touching Zoho or SignalHire.

    Useful for testing your formatter logic or validating a known candidate payload.

    Args:
        candidate_json (str): Raw JSON string of a SignalHire candidate object

    Returns:
        str: JSON dict of {field_name: formatted_value} for all 20 CRM fields
    """
    try:
        raw = json.loads(candidate_json)
        candidate = Candidate.model_validate(raw)
        fields = format_candidate(candidate)

        # Also generate an AI snapshot preview
        ai_snapshot = await generate_ai_snapshot(candidate)
        fields["AI_Profile_Snapshot"] = ai_snapshot

        return json.dumps(fields, ensure_ascii=False, indent=2)
    except json.JSONDecodeError as exc:
        return json.dumps({"status": "error", "message": f"Invalid JSON: {exc}"})
    except Exception as exc:
        return json.dumps({"status": "error", "message": str(exc)})


@mcp.tool(
    name="enrich_reprocess_failed",
    annotations={
        "title": "Re-trigger Enrichment for Failed / Error Records",
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": True,
    },
)
async def enrich_reprocess_failed(params: BatchReprocessInput) -> str:
    """
    Find Zoho Enrich records with Failed or Error status and re-trigger them.

    By default runs as dry_run=True, which only lists affected records.
    Set dry_run=False to actually re-submit them to SignalHire.

    Args:
        params (BatchReprocessInput):
            - dry_run (bool): True = list only, False = actually reprocess (default True)
            - limit (int): Max records to process (default 20, max 100)

    Returns:
        str: JSON {"found": int, "records": [...], "reprocessed": int}
    """
    from src.tools.zoho import _zoho_request

    # Search for failed records
    failed_records = []
    for status_prefix in ["Failed:", "Error:"]:
        try:
            data = await _zoho_request(
                "GET",
                "Enrich/search",
                params={
                    "criteria": f"(Enrich_Status:starts_with:{status_prefix})",
                    "fields": "id,Info,Enrich_Status",
                    "per_page": params.limit,
                },
            )
            failed_records.extend(data.get("data", []))
        except Exception:
            pass  # 204 = no results for this prefix

    # Deduplicate (a record can't have two statuses, but just in case)
    seen_ids: set[str] = set()
    unique_records = []
    for r in failed_records:
        if r["id"] not in seen_ids:
            seen_ids.add(r["id"])
            unique_records.append(r)

    unique_records = unique_records[: params.limit]

    result = {
        "found": len(unique_records),
        "records": [{"id": r["id"], "info": r.get("Info"), "status": r.get("Enrich_Status")} for r in unique_records],
        "reprocessed": 0,
        "dry_run": params.dry_run,
    }

    if params.dry_run:
        result["message"] = "Dry run — set dry_run=False to reprocess these records"
        return json.dumps(result, ensure_ascii=False, indent=2)

    # Actually reprocess
    reprocessed = 0
    errors = []
    for record in unique_records:
        record_id = record["id"]
        info = (record.get("Info") or "").strip()
        if not info:
            errors.append(f"Record {record_id} has no Info value — skipping")
            continue
        await zoho_update_record(record_id, {"Enrich_Status": "Pending"})
        try:
            await signalhire_search(info, record_id)
            reprocessed += 1
        except Exception as exc:
            errors.append(f"Record {record_id}: {exc}")
            await zoho_update_record(record_id, {"Enrich_Status": f"Error: {exc!s:.80}"})

    result["reprocessed"] = reprocessed
    if errors:
        result["errors"] = errors  # type: ignore[assignment]

    return json.dumps(result, ensure_ascii=False, indent=2)
