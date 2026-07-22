"""
main.py — Application entrypoint.

Starts two things concurrently:
  1. The FastAPI callback server (handles SignalHire callbacks + Zoho webhooks)
  2. The FastMCP server (exposes tools to Claude / MCP clients)

Also starts the background poller if POLL_INTERVAL_SECONDS > 0.

Usage:
  python main.py                     # stdio MCP + callback server
  python main.py --mcp-transport http # HTTP MCP + callback server

Environment:
  See .env.example for all configuration options.
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import sys

import uvicorn

from src.config import settings

# ── Logging ───────────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
    stream=sys.stderr,  # Never write to stdout — MCP stdio uses it
)
logger = logging.getLogger(__name__)


# ── Startup helpers ───────────────────────────────────────────────────────────

async def _run_callback_server() -> None:
    """Run the FastAPI callback server via uvicorn."""
    from src.callback.server import app as callback_app

    config = uvicorn.Config(
        callback_app,
        host="0.0.0.0",
        port=settings.callback_port,
        log_level="info",
        access_log=True,
    )
    server = uvicorn.Server(config)
    await server.serve()


async def _run_poller() -> None:
    """Run the Zoho polling loop."""
    from src.callback.poller import run_poller
    await run_poller()


async def _run_mcp_stdio() -> None:
    """Run MCP server over stdio (for Claude Desktop / local clients)."""
    from src.server import mcp
    await mcp.run_async(transport="stdio")


async def _run_mcp_http() -> None:
    """Run MCP server over streamable HTTP."""
    from src.server import mcp
    await mcp.run_async(transport="streamable-http", port=settings.mcp_port)


# ── Main ──────────────────────────────────────────────────────────────────────

async def _amain(mcp_transport: str) -> None:
    tasks = []

    # Always start the callback server
    tasks.append(asyncio.create_task(_run_callback_server(), name="callback-server"))

    # Start poller if configured (alternative to Zoho webhook)
    if settings.poll_interval_seconds > 0:
        tasks.append(asyncio.create_task(_run_poller(), name="poller"))
        logger.info("Poller enabled — interval: %ds", settings.poll_interval_seconds)
    else:
        logger.info("Poller disabled (POLL_INTERVAL_SECONDS=0) — using Zoho webhooks only")

    # MCP transport
    if mcp_transport == "stdio":
        logger.info("MCP transport: stdio")
        tasks.append(asyncio.create_task(_run_mcp_stdio(), name="mcp-stdio"))
    else:
        logger.info("MCP transport: HTTP on port %d", settings.mcp_port)
        tasks.append(asyncio.create_task(_run_mcp_http(), name="mcp-http"))

    logger.info(
        "Callback server starting on port %d  |  %s",
        settings.callback_port,
        settings.callback_base_url,
    )

    try:
        # Run all tasks until one fails or KeyboardInterrupt
        done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_EXCEPTION)

        for task in done:
            exc = task.exception()
            if exc:
                logger.error("Task %s raised an exception: %s", task.get_name(), exc, exc_info=exc)

        for task in pending:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    except asyncio.CancelledError:
        logger.info("Main loop cancelled — shutting down")


def main() -> None:
    parser = argparse.ArgumentParser(description="SignalHire → Zoho CRM Enrichment MCP Server")
    parser.add_argument(
        "--mcp-transport",
        choices=["stdio", "http"],
        default=settings.mcp_transport,
        help="MCP transport: 'stdio' (default, for Claude Desktop) or 'http' (remote)",
    )
    args = parser.parse_args()

    try:
        asyncio.run(_amain(args.mcp_transport))
    except KeyboardInterrupt:
        logger.info("Interrupted — goodbye.")


if __name__ == "__main__":
    main()
