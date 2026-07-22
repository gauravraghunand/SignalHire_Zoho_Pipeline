"""
callback/poller.py — Background polling worker (alternative to Zoho webhook).

Polls Zoho every POLL_INTERVAL_SECONDS for Enrich records where Enrich_Status
is blank (newly created). For each unprocessed record, triggers a SignalHire search.

Use this if you cannot configure a Zoho Workflow webhook.
Both the poller and webhook can run simultaneously — the Enrich_Status="Pending"
flag prevents double-processing.
"""
from __future__ import annotations

import asyncio
import logging

from src.config import settings
from src.tools.signalhire import signalhire_search
from src.tools.zoho import zoho_list_pending_records, zoho_update_record

logger = logging.getLogger(__name__)


async def run_poller() -> None:
    """
    Infinite polling loop. Intended to run as a background asyncio task.
    Stops cleanly on CancelledError.
    """
    logger.info(
        "Poller started — checking every %ds for new Enrich records",
        settings.poll_interval_seconds,
    )

    while True:
        try:
            await _poll_once()
        except asyncio.CancelledError:
            logger.info("Poller cancelled — shutting down")
            return
        except Exception as exc:
            # Never crash the poller loop — log and keep going
            logger.error("Poller error: %s", exc, exc_info=True)

        await asyncio.sleep(settings.poll_interval_seconds)


async def _poll_once() -> None:
    """Single polling iteration."""
    records = await zoho_list_pending_records(limit=50)

    if not records:
        logger.debug("No pending Enrich records found")
        return

    logger.info("Found %d pending Enrich record(s)", len(records))

    for record in records:
        record_id: str = record.get("id", "")
        info: str = record.get("Info", "").strip()

        if not record_id or not info:
            logger.warning("Skipping record with missing id or Info: %s", record)
            continue

        # Mark Pending first — prevents re-processing on next poll
        await zoho_update_record(record_id, {"Enrich_Status": "Pending"})

        try:
            result = await signalhire_search(info, record_id)
            logger.info(
                "Queued SignalHire search for record %s info=%r requestId=%s",
                record_id, info, result.get("requestId"),
            )
        except Exception as exc:
            logger.error(
                "SignalHire search failed for record %s: %s", record_id, exc
            )
            await zoho_update_record(record_id, {"Enrich_Status": f"Error: {exc!s:.120}"})
