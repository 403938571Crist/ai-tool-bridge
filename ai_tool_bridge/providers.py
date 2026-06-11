"""LLM provider helpers."""

from __future__ import annotations

import logging
import os
import time

import openai
from openai import OpenAI


def make_client(cfg: dict, logger: logging.Logger | None = None) -> OpenAI:
    """Create an OpenAI-compatible client using config or environment keys."""

    api_key = (
        cfg.get("kimi_api_key")
        or os.environ.get("KIMI_API_KEY")
        or os.environ.get("MOONSHOT_API_KEY")
        or os.environ.get("OPENAI_API_KEY")
        or ""
    )
    base_url = cfg.get("kimi_base_url", "https://api.moonshot.cn/v1")
    if not api_key and logger:
        logger.warning("No API key is configured. Requests to /chat will fail until one is provided.")
    if not api_key:
        api_key = "missing-api-key"
    return OpenAI(api_key=api_key, base_url=base_url)


def llm_call(
    client: OpenAI,
    logger: logging.Logger,
    max_retries: int = 5,
    **kwargs,
):
    """Call ``client.chat.completions.create`` with retry handling."""

    last_exc: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            return client.chat.completions.create(**kwargs)
        except openai.APIStatusError as exc:
            if exc.status_code != 429:
                raise
            last_exc = exc
        except (openai.APIConnectionError, openai.APITimeoutError) as exc:
            last_exc = exc
        except Exception:
            raise

        if attempt >= max_retries:
            assert last_exc is not None
            raise last_exc

        wait = min(60, 4 * (2**attempt))
        logger.warning(
            "LLM temporarily unavailable (%s). Retry %d/%d in %ds.",
            type(last_exc).__name__,
            attempt + 1,
            max_retries,
            wait,
        )
        time.sleep(wait)
