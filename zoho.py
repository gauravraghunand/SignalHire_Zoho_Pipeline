"""
tools/zoho.py — Zoho CRM REST API v2 client.

Handles:
  • OAuth2 token refresh (auto-refreshes when expired)
  • Search Enrich module for records by field value
  • Update Enrich record with enriched fields
  • List records pending enrichment
"""
from __future__ import annotations

import json
import logging
import time
from typing import Any, Optional

import httpx

from src.config import settings

logger = logging.getLogger(__name__)

# ── Token cache ───────────────────────────────────────────────────────────────

_access_token: Optional[str] = None
_token_expires_at: float = 0.0
_TOKEN_BUFFER_SECONDS = 60  # Refresh a minute before actual expiry


async def _get_access_token() -> str:
    """Return a valid Zoho access token, refreshing automatically when needed."""
    global _access_token, _token_expires_at

    if _access_token and time.time() < _token_expires_at:
        return _access_token

    logger.debug("Refreshing Zoho access token…")
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            settings.zoho_accounts_url,
            params={
                "grant_type": "refresh_token",
                "client_id": settings.zoho_client_id,
                "client_secret": settings.zoho_client_secret,
                "refresh_token": settings.zoho_refresh_token,
            },
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()

    if "access_token" not in data:
        raise RuntimeError(f"Zoho token refresh failed: {data}")

    _access_token = data["access_token"]
    expires_in = int(data.get("expires_in", 3600))
    _token_expires_at = time.time() + expires_in - _TOKEN_BUFFER_SECONDS
    logger.debug("Zoho token refreshed; expires in %ds", expires_in)
    return _access_token  # type: ignore[return-value]


def _headers() -> dict[str, str]:
    raise RuntimeError("Use _async_headers() — this client is async only")


async def _async_headers() -> dict[str, str]:
    token = await _get_access_token()
    return {"Authorization": f"Zoho-oauthtoken {token}", "Content-Type": "application/json"}


# ── Retry helper ──────────────────────────────────────────────────────────────

async def _zoho_request(
    method: str,
    path: str,
    *,
    params: Optional[dict] = None,
    json_body: Optional[dict] = None,
    retries: int = 3,
) -> dict[str, Any]:
    """Make an authenticated Zoho API call with exponential backoff on 429/5xx."""
    url = f"{settings.zoho_base_url}/{path.lstrip('/')}"
    headers = await _async_headers()

    for attempt in range(retries):
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.request(
                method,
                url,
                headers=headers,
                params=params,
                json=json_body,
            )

        if resp.status_code == 429:
            wait = 2 ** attempt
            logger.warning("Zoho rate limit hit; waiting %ds (attempt %d)", wait, attempt + 1)
            import asyncio
            await asyncio.sleep(wait)
            continue

        resp.raise_for_status()

        # Zoho returns empty body on successful PATCH/PUT with no body
        if not resp.content:
            return {}
        return resp.json()

    raise RuntimeError(f"Zoho request failed after {retries} retries: {method} {url}")


# ── Public API ────────────────────────────────────────────────────────────────

async def zoho_search_by_info(info_value: str) -> Optional[dict[str, Any]]:
    """
    Find the first Enrich record whose Info field matches info_value exactly.
    Returns the record dict or None if not found.
    """
    try:
        data = await _zoho_request(
            "GET",
            "Enrich/search",
            params={"criteria": f"(Info:equals:{info_value})", "fields": "id,Info,Enrich_Status"},
        )
        records = data.get("data", [])
        return records[0] if records else None
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 204:  # Zoho returns 204 for no results
            return None
        raise


async def zoho_list_pending_records(limit: int = 50) -> list[dict[str, Any]]:
    """
    Return up to `limit` Enrich records where Enrich_Status is empty/null
    (i.e., newly created records that haven't been processed yet).
    """
    try:
        data = await _zoho_request(
            "GET",
            "Enrich/search",
            params={
                "criteria": "(Enrich_Status:equals:)",
                "fields": "id,Info,Enrich_Status",
                "per_page": limit,
            },
        )
        return data.get("data", [])
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 204:
            return []
        raise


async def zoho_update_record(record_id: str, fields: dict[str, Any]) -> bool:
    """
    Update an Enrich record with the given field map.
    Skips None values — Zoho ignores keys that are present but empty string.
    Returns True on success.
    """
    # Strip None values; keep empty strings (clears the field in Zoho)
    clean_fields = {k: v for k, v in fields.items() if v is not None}
    clean_fields["id"] = record_id

    body = {"data": [clean_fields]}
    data = await _zoho_request("PUT", "Enrich", json_body=body)

    results = data.get("data", [{}])
    status = results[0].get("status", "error") if results else "error"
    if status != "success":
        logger.error("Zoho update returned non-success: %s", results)
    return status == "success"


async def zoho_get_credits() -> dict[str, Any]:
    """Check remaining SignalHire credits (convenience — calls SignalHire, not Zoho)."""
    # This is just a passthrough; see signalhire.py for the real call.
    raise NotImplementedError("Call signalhire_get_credits() from tools/signalhire.py instead")
