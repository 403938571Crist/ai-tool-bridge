"""Helpers for serializing SSE events."""

from __future__ import annotations

import asyncio
import json
from typing import Any, AsyncGenerator


def sse(data: Any) -> str:
    """Serialize a payload as an SSE ``data:`` event."""

    payload = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
    return f"data: {payload}\n\n"


async def stream_tokens(text: str, chunk_size: int = 4) -> AsyncGenerator[str, None]:
    """Chunk plain text into token-like SSE events."""

    for index in range(0, len(text), chunk_size):
        yield sse({"token": text[index : index + chunk_size]})
        await asyncio.sleep(0)
