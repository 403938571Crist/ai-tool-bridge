"""Entry point for the soccer coach command bridge."""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

from fastapi import Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from ai_tool_bridge import create_app, load_config, make_client, run, setup_logging  # noqa: E402

from soccer_command_bridge.executor import execute_tool  # noqa: E402
from soccer_command_bridge.soccer_policy import SoccerCoachPolicy  # noqa: E402
from soccer_command_bridge.review_api import ReviewApiClient  # noqa: E402


APP_DIR = Path(__file__).resolve().parent


class ToolExecuteRequest(BaseModel):
    tool: str
    params: dict = Field(default_factory=dict)
    context: dict = Field(default_factory=dict)
    command_text: str | None = None
    confirmation_token: str | None = None
    idempotency_key: str | None = None
    expected_version: int | None = None
    confirmed: bool = False


def load_soccer_config() -> dict:
    config = load_config(APP_DIR)
    config.setdefault("cors_origins", ["http://127.0.0.1:5173", "http://localhost:5173"])
    if not (APP_DIR / "config.json").exists():
        config["service_port"] = 8090
        config["log_path"] = "logs/soccer-coach-command.log"
        config["review_api_base_url"] = "http://127.0.0.1:8081"
    return config


def build_app(review_client=None):
    config = load_soccer_config()
    logger = setup_logging(config, "soccer_coach_command")
    client = make_client(config, logger)
    app = create_app(
        policy=SoccerCoachPolicy(),
        config=config,
        logger=logger,
        llm_client=client,
        model=config["kimi_model"],
        app_title="Soccer Coach Command Bridge",
        app_version="0.1.0",
    )
    executor_client = review_client or ReviewApiClient(config.get("review_api_base_url", "http://127.0.0.1:8081"))

    @app.post("/tool/execute")
    async def tool_execute(request: ToolExecuteRequest, http_request: Request):
        request_id = http_request.headers.get("X-Request-Id") or f"req_{uuid.uuid4().hex}"
        actor = (request.context or {}).get("actor") or {}
        logger.info(
            "[%s] POST /tool/execute tool=%s actor=%s session=%s event=%s pack=%s",
            request_id,
            request.tool,
            actor.get("user_id", "missing"),
            request.context.get("session_key"),
            request.params.get("event_id") or request.context.get("current_event_id"),
            request.params.get("pack_id") or request.context.get("current_pack_id"),
        )
        result = execute_tool(
            executor_client,
            tool=request.tool,
            params=request.params,
            context=request.context,
            command_text=request.command_text,
            confirmation_token=request.confirmation_token,
            idempotency_key=request.idempotency_key,
            request_id=request_id,
            expected_version=request.expected_version,
            confirmed=request.confirmed,
        )
        return JSONResponse(result, headers={"X-Request-Id": request_id})

    return app


def main() -> None:
    run(build_app(), load_soccer_config())


if __name__ == "__main__":
    main()
