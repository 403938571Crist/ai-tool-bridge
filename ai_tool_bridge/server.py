"""FastAPI application factory for bridge services."""

from __future__ import annotations

import asyncio
import logging
import os
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from openai import OpenAI

from .engine import chat_stream
from .models import ChatRequest
from .policy import BridgePolicy


def create_app(
    policy: BridgePolicy,
    config: dict,
    logger: logging.Logger,
    llm_client: OpenAI,
    model: str,
    static_dir: Path | None = None,
    app_title: str = "AI Tool Bridge",
    app_version: str = "0.1.0",
) -> FastAPI:
    """Create a FastAPI app exposing ``/chat`` and ``/health`` endpoints."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        logger.info("%s starting model=%s port=%s", app_title, model, config.get("service_port", 8000))
        yield
        logger.info("%s stopping", app_title)

    app = FastAPI(title=app_title, version=app_version, lifespan=lifespan)
    cors_origins = config.get("cors_origins") or []
    if isinstance(cors_origins, str):
        cors_origins = [origin.strip() for origin in cors_origins.split(",") if origin.strip()]
    if cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=cors_origins,
            allow_methods=["GET", "POST", "OPTIONS"],
            allow_headers=["*"],
        )

    if static_dir is not None:
        static_dir.mkdir(exist_ok=True)
        app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    @app.post("/chat")
    async def chat(req: ChatRequest, request: Request):
        request_id = request.headers.get("X-Request-Id") or f"req_{uuid.uuid4().hex[:12]}"
        logger.info("[%s] POST /chat messages=%d", request_id, len(req.messages))
        return StreamingResponse(
            chat_stream(req, policy, llm_client, model, logger, request_id),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "X-Request-Id": request_id},
        )

    @app.post("/shutdown")
    async def shutdown():
        logger.info("Received /shutdown request")
        asyncio.get_event_loop().call_later(1.0, lambda: os._exit(0))
        return {"status": "shutting_down"}

    return app


def run(app: FastAPI, config: dict) -> None:
    """Run the FastAPI app with uvicorn."""

    port = int(config.get("service_port", 8000))
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
