import logging

from fastapi.testclient import TestClient

from ai_tool_bridge.policy import BridgePolicy
from ai_tool_bridge.registry import ToolMeta
from ai_tool_bridge.server import create_app


class HeaderPolicy(BridgePolicy):
    registry = {
        "example_tool": ToolMeta(
            name="example_tool",
            display="Example Tool",
            description="A deterministic tool.",
            requires_confirmation=False,
        )
    }

    def build_system_prompt(self, context):
        return "system"

    def fast_path_tool_call(self, messages, context, last_tool):
        return "example_tool", {"ok": True}


def test_chat_propagates_x_request_id_header():
    app = create_app(
        policy=HeaderPolicy(),
        config={"service_port": 8090},
        logger=logging.getLogger("test.server"),
        llm_client=object(),
        model="test-model",
    )
    client = TestClient(app)

    response = client.post(
        "/chat",
        headers={"X-Request-Id": "req_chat"},
        json={"messages": [{"role": "user", "content": "run"}], "context": {}},
    )

    assert response.status_code == 200
    assert response.headers["X-Request-Id"] == "req_chat"
    assert '"name": "example_tool"' in response.text


def test_chat_allows_configured_frontend_cors_preflight():
    app = create_app(
        policy=HeaderPolicy(),
        config={"service_port": 8090, "cors_origins": ["http://127.0.0.1:5173"]},
        logger=logging.getLogger("test.server"),
        llm_client=object(),
        model="test-model",
    )
    client = TestClient(app)

    response = client.options(
        "/chat",
        headers={
            "Origin": "http://127.0.0.1:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-request-id",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:5173"
    assert "x-request-id" in response.headers["access-control-allow-headers"].lower()
