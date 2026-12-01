"""Custom asyncio event loop factory for Windows compatibility with psycopg v3."""

import asyncio


def selector_loop_factory() -> asyncio.AbstractEventLoop:
    """Return a SelectorEventLoop instance so psycopg3 async works on Windows."""
    return asyncio.SelectorEventLoop()
