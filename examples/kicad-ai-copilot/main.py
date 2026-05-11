"""Entry point for the KiCad AI Copilot demo."""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from ai_tool_bridge import create_app, load_config, make_client, setup_logging  # noqa: E402

from kicad_policy import KicadPolicy  # noqa: E402
from kicad_tools import KicadExecutorClient, build_demo_context  # noqa: E402


DEMO_DIR = Path(__file__).resolve().parent
STATIC_DIR = DEMO_DIR / "static"
DEMO_BOARD_DIR = DEMO_DIR / "demo-board"
DEFAULT_BOARD_PATH = DEMO_BOARD_DIR / "demo-board.kicad_pcb"
DEFAULT_MOCK_BOARD_PATH = DEMO_BOARD_DIR / "mock-board.json"


class ExecuteToolRequest(BaseModel):
    tool: str
    params: dict = Field(default_factory=dict)
    context: dict = Field(default_factory=dict)


def get_demo_context() -> dict:
    config = load_config(DEMO_DIR)
    board_path = Path(config.get("board_path") or DEFAULT_MOCK_BOARD_PATH)
    output_dir = Path(config.get("output_dir") or DEMO_BOARD_DIR / "outputs")
    return build_demo_context(
        board_path=board_path,
        executor_url=config.get("executor_url", "http://127.0.0.1:9002"),
        output_dir=output_dir,
    )


def build_demo_app() -> FastAPI:
    config = load_config(DEMO_DIR)
    logger = setup_logging(config, "kicad_ai_copilot")
    client = make_client(config, logger)
    bridge_app = create_app(
        policy=KicadPolicy(),
        config=config,
        logger=logger,
        llm_client=client,
        model=config["kimi_model"],
    )

    app = FastAPI(title="KiCad AI Copilot", version="0.1.0")
    app.mount("/api", bridge_app)
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/")
    async def root():
        return FileResponse(STATIC_DIR / "chat.html")

    @app.get("/chat")
    async def chat_page():
        return FileResponse(STATIC_DIR / "chat.html")

    @app.get("/demo-context")
    async def demo_context():
        return JSONResponse(get_demo_context())

    @app.post("/tool/execute")
    async def execute_tool(request: ExecuteToolRequest):
        merged_context = get_demo_context()
        merged_context.update(request.context or {})
        executor = KicadExecutorClient(merged_context["executor_url"])
        try:
            result = executor.execute(request.tool, request.params, merged_context)
        except RuntimeError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return JSONResponse(result)

    @app.get("/executor/health")
    async def executor_health():
        context = get_demo_context()
        executor = KicadExecutorClient(context["executor_url"])
        try:
            return JSONResponse(executor.health())
        except Exception as exc:  # pragma: no cover - connectivity dependent
            logger.warning("executor health check failed: %s", exc)
            return JSONResponse({"status": "error", "message": str(exc)}, status_code=502)

    return app


def main() -> None:
    app = build_demo_app()
    config = load_config(DEMO_DIR)
    port = int(config.get("service_port", 8000))
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
