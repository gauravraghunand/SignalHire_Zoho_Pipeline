"""
tools/signalhire.py — SignalHire API client.

Handles:
  • POST /candidate/search  (async — results arrive via callback)
  • GET  /credits           (sync — immediate response)
"""
from __future__ import annotations

import logging
from typing import Any

import httpx

from src.config import settings

logger = logging.getLogger(__name__)

_SH_HEADERS = {"apikey": settings.signalhire_api_key, "Content-Type": "application/json"}


async def signalhire_search(
    item: str,
    record_id: str,
    without_contacts: bool = False,
) -> dict[str, Any]:
    """
    Submit one identifier (LinkedIn URL / email / phone / uid) to SignalHire.

    SignalHire accepts the request and returns 201 + {"requestId": N}.
    The actual enrichment data arrives later via the callbackUrl.

    Args:
        item:             The identifier string (LinkedIn URL, email, phone, uid).
        record_id:        Zoho record ID — embedded in the callbackUrl so the
                          callback handler can route results without a DB lookup.
        without_contacts: If True, request profile-only (no emails/phones).
                          Requires separate credit type.

    Returns:
        {"requestId": int}  on 201 success.
    """
    callback_url = f"{settings.callback_base_url}/callback/signalhire?record_id={record_id}"
    payload: dict[str, Any] = {
        "items": [item],
        "callbackUrl": callback_url,
    }
    if without_contacts:
        payload["withoutContacts"] = True

    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            f"{settings.signalhire_base_url}/candidate/search",
            headers=_SH_HEADERS,
            json=payload,
        )

    if resp.status_code == 201:
        logger.info(
            "SignalHire accepted item=%r record_id=%s → %s",
            item, record_id, resp.json(),
        )
        return resp.json()

    if resp.status_code == 429:
        raise RuntimeError(
            "SignalHire rate limit exceeded (600 elements/min). "
            "Implement exponential backoff or reduce request frequency."
        )

    resp.raise_for_status()
    return {}  # unreachable but keeps type-checker happy


async def signalhire_get_credits(without_contacts: bool = False) -> dict[str, Any]:
    """
    Return remaining SignalHire credits.

    Args:
        without_contacts: If True, check credits for the without-contacts tier.

    Returns:
        {"credits": int}
    """
    params = {"withoutContacts": "true"} if without_contacts else {}

    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.get(
            f"{settings.signalhire_base_url}/credits",
            headers=_SH_HEADERS,
            params=params,
        )
    resp.raise_for_status()
    return resp.json()
