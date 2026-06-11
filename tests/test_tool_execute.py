from fastapi.testclient import TestClient

from soccer_command_bridge.executor import execute_tool
from soccer_command_bridge.main import build_app


CONTEXT = {
    "session_key": "league_cup_arsfc",
    "current_event_id": "evt_abc123",
    "current_clip_id": "clip_abc123",
    "current_pack_id": "pack_finishing",
    "actor": {
        "user_id": "coach_demo",
        "display_name": "Coach Demo",
        "roles": ["COACH"],
    },
}


class FakeReviewClient:
    def __init__(self):
        self.calls = []

    def create_decision(self, event_id, payload, actor, request_id, idempotency_key=None):
        self.calls.append(("create_decision", event_id, payload, actor, request_id, idempotency_key))
        return {
            "decision_id": "rd_1",
            "event_id": event_id,
            "new_status": payload["decision"],
            "request_id": request_id,
        }

    def add_pack_item(self, pack_id, payload, actor, request_id, idempotency_key=None):
        self.calls.append(("add_pack_item", pack_id, payload, actor, request_id, idempotency_key))
        return {
            "item": {"item_id": "rpi_1", "pack_id": pack_id, "event_id": payload["event_id"]},
            "request_id": request_id,
        }

    def command_preview(self, tool, params, context, command_text, idempotency_key, actor, request_id):
        self.calls.append(("command_preview", tool, params, context, command_text, idempotency_key, actor, request_id))
        return {
            "status": "preview",
            "requires_confirmation": True,
            "summary": "Will affect 5 candidate clips.",
            "affected_items": [{"event_id": "evt_abc123", "clip_id": "clip_abc123"}],
            "preview_id": "preview_1",
            "confirmation_token": "token_1",
            "expires_at": "2026-06-02T03:00:00Z",
            "request_id": request_id,
            "refresh_hint": {"feed": False, "packs": False},
        }

    def command_execute(self, tool, params, context, command_text, confirmation_token, idempotency_key, actor, request_id, expected_version=None):
        self.calls.append(
            (
                "command_execute",
                tool,
                params,
                context,
                command_text,
                confirmation_token,
                idempotency_key,
                actor,
                request_id,
                expected_version,
            )
        )
        return {
            "status": "ok",
            "tool": tool,
            "summary": "Executed command.",
            "data": {"affected_count": 5},
            "request_id": request_id,
            "refresh_hint": {"feed": True, "packs": True},
        }

    def get_pack_playback(self, pack_id, actor, request_id):
        self.calls.append(("get_pack_playback", pack_id, actor, request_id))
        return {"pack_id": pack_id, "items": [], "request_id": request_id}

    def export_pack_timecodes(self, pack_id, output_format, actor, request_id):
        self.calls.append(("export_pack_timecodes", pack_id, output_format, actor, request_id))
        return {"pack_id": pack_id, "format": output_format, "request_id": request_id}


def test_execute_set_review_preset_returns_ui_hint_without_actor_or_review_call():
    fake = FakeReviewClient()

    result = execute_tool(
        fake,
        tool="set_review_preset",
        params={"preset": "SHOT_CANDIDATES"},
        context={},
        request_id="req_ui",
    )

    assert result["status"] == "ok"
    assert result["tool"] == "set_review_preset"
    assert result["request_id"] == "req_ui"
    assert result["refresh_hint"] == {"feed": True}
    assert fake.calls == []


def test_execute_add_current_clip_to_pack_calls_review_server_with_actor_and_idempotency():
    fake = FakeReviewClient()

    result = execute_tool(
        fake,
        tool="add_current_clip_to_pack",
        params={
            "event_id": "evt_abc123",
            "clip_id": "clip_abc123",
            "pack_id": "pack_finishing",
            "title": "CYAN #8 shot candidate",
            "note": "",
        },
        context=CONTEXT,
        request_id="req_add",
        idempotency_key="idem_add",
    )

    assert result["status"] == "ok"
    assert result["request_id"] == "req_add"
    assert result["refresh_hint"] == {"feed": True, "packs": True, "selected_event_id": "evt_abc123"}
    call = fake.calls[0]
    assert call[0] == "add_pack_item"
    assert call[1] == "pack_finishing"
    assert call[2]["event_id"] == "evt_abc123"
    assert call[2]["clip_id"] == "clip_abc123"
    assert call[2]["idempotency_key"] == "idem_add"
    assert call[3].user_id == "coach_demo"
    assert call[4] == "req_add"
    assert call[5] == "idem_add"


def test_execute_skip_current_clip_calls_decision_api_with_request_id():
    fake = FakeReviewClient()

    result = execute_tool(
        fake,
        tool="skip_current_clip",
        params={"event_id": "evt_abc123", "note": "not useful"},
        context=CONTEXT,
        request_id="req_skip",
        idempotency_key="idem_skip",
    )

    assert result["status"] == "ok"
    assert result["request_id"] == "req_skip"
    call = fake.calls[0]
    assert call[0] == "create_decision"
    assert call[2]["decision"] == "SKIPPED"
    assert call[2]["idempotency_key"] == "idem_skip"
    assert call[4] == "req_skip"


def test_execute_reject_uses_review_server_confirmation_flow_and_ignores_legacy_confirmed_flag():
    fake = FakeReviewClient()

    preview = execute_tool(
        fake,
        tool="reject_current_clip",
        params={"event_id": "evt_abc123", "note": "false positive"},
        context=CONTEXT,
        command_text="reject this clip",
        idempotency_key="idem_reject",
        request_id="req_reject_preview",
        confirmed=True,
    )

    assert preview["status"] == "preview"
    assert preview["requires_confirmation"] is True
    assert preview["confirmation_token"] == "token_1"
    assert [call[0] for call in fake.calls] == ["command_preview"]
    assert fake.calls[0][4] == "reject this clip"
    assert fake.calls[0][5] == "idem_reject"

    executed = execute_tool(
        fake,
        tool="reject_current_clip",
        params={"event_id": "evt_abc123", "note": "false positive"},
        context=CONTEXT,
        command_text="reject this clip",
        confirmation_token="token_1",
        idempotency_key="idem_reject",
        request_id="req_reject_execute",
    )

    assert executed["status"] == "ok"
    assert fake.calls[1][0] == "command_execute"
    assert fake.calls[1][5] == "token_1"
    assert fake.calls[1][6] == "idem_reject"


def test_execute_bulk_preview_and_token_confirmed_execute():
    fake = FakeReviewClient()
    params = {"session_key": "league_cup_arsfc", "preset": "SHOT_CANDIDATES", "pack_id": "pack_finishing"}

    preview = execute_tool(
        fake,
        tool="bulk_add_clips_to_pack",
        params=params,
        context=CONTEXT,
        command_text="add all shot candidates",
        idempotency_key="idem_bulk",
        request_id="req_bulk_preview",
    )
    confirmed = execute_tool(
        fake,
        tool="bulk_add_clips_to_pack",
        params=params,
        context=CONTEXT,
        command_text="add all shot candidates",
        confirmation_token="token_1",
        idempotency_key="idem_bulk",
        request_id="req_bulk_execute",
    )

    assert preview["status"] == "preview"
    assert preview["requires_confirmation"] is True
    assert preview["preview_id"] == "preview_1"
    assert preview["confirmation_token"] == "token_1"
    assert preview["affected_items"] == [{"event_id": "evt_abc123", "clip_id": "clip_abc123"}]
    assert confirmed["status"] == "ok"
    assert [call[0] for call in fake.calls] == ["command_preview", "command_execute"]


def test_execute_missing_actor_for_write_returns_auth_required_with_request_id():
    fake = FakeReviewClient()

    result = execute_tool(
        fake,
        tool="add_current_clip_to_pack",
        params={"event_id": "evt_abc123", "clip_id": "clip_abc123", "pack_id": "pack_finishing"},
        context={},
        request_id="req_missing_actor",
    )

    assert result["status"] == "error"
    assert result["error"]["code"] == "AUTH_REQUIRED"
    assert result["error"]["request_id"] == "req_missing_actor"
    assert fake.calls == []


def test_tool_execute_route_uses_header_request_id_and_token_protocol():
    fake = FakeReviewClient()
    app = build_app(review_client=fake)
    client = TestClient(app)

    response = client.post(
        "/tool/execute",
        headers={"X-Request-Id": "req_route"},
        json={
            "tool": "bulk_add_clips_to_pack",
            "params": {"session_key": "league_cup_arsfc", "preset": "SHOT_CANDIDATES", "pack_id": "pack_finishing"},
            "context": CONTEXT,
            "command_text": "add all shot candidates",
            "idempotency_key": "idem_route",
            "confirmation_token": "token_1",
            "confirmed": False,
        },
    )

    assert response.status_code == 200
    assert response.headers["X-Request-Id"] == "req_route"
    assert response.json()["status"] == "ok"
    assert response.json()["request_id"] == "req_route"
    assert fake.calls[0][0] == "command_execute"
    assert fake.calls[0][5] == "token_1"
