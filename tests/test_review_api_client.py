import io
import json
import urllib.error

import pytest

from soccer_command_bridge.review_api import ActorContext, ReviewApiClient, ReviewApiError, ReviewApiUnavailable


def test_review_api_client_rejects_video_server_base_url():
    with pytest.raises(ValueError, match="soccer-review-server"):
        ReviewApiClient("http://127.0.0.1:8080")


def test_review_api_client_appends_api_v1_and_forwards_contract_headers_and_body(monkeypatch):
    captured = {}

    class FakeResponse:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def read(self):
            return json.dumps({"status": "preview", "request_id": "req_1"}).encode("utf-8")

        def getheader(self, name, default=None):
            return "application/json"

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["timeout"] = timeout
        captured["headers"] = dict(request.header_items())
        captured["body"] = json.loads(request.data.decode("utf-8"))
        return FakeResponse()

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    actor = ActorContext(user_id="coach_demo", display_name="Coach Demo", roles=["COACH"])
    client = ReviewApiClient("http://127.0.0.1:8081", timeout_s=3)
    result = client.command_preview(
        "bulk_add_clips_to_pack",
        {"session_key": "league_cup_arsfc", "pack_id": "pack_finishing"},
        {"session_key": "league_cup_arsfc"},
        "add all shot candidates",
        "idem_1",
        actor,
        "req_1",
    )

    assert result["status"] == "preview"
    assert captured["url"] == "http://127.0.0.1:8081/api/v1/review/commands/preview"
    assert captured["timeout"] == 3
    headers = {key.lower(): value for key, value in captured["headers"].items()}
    assert headers["x-actor-id"] == "coach_demo"
    assert headers["x-actor-name"] == "Coach Demo"
    assert headers["x-actor-roles"] == "COACH"
    assert headers["x-request-id"] == "req_1"
    assert headers["idempotency-key"] == "idem_1"
    assert captured["body"] == {
        "tool": "bulk_add_clips_to_pack",
        "params": {"session_key": "league_cup_arsfc", "pack_id": "pack_finishing"},
        "context": {"session_key": "league_cup_arsfc"},
        "command_text": "add all shot candidates",
        "idempotency_key": "idem_1",
    }


def test_review_api_client_preserves_review_server_error_codes(monkeypatch):
    def fake_urlopen(request, timeout):
        body = json.dumps(
            {
                "error": {
                    "code": "CONFIRMATION_TOKEN_INVALID",
                    "message": "Token expired.",
                    "request_id": "req_bad",
                    "details": {"field": "confirmation_token"},
                }
            }
        ).encode("utf-8")
        response = urllib.error.HTTPError(
            request.full_url,
            409,
            "Conflict",
            {"Content-Type": "application/json", "X-Request-Id": "req_bad"},
            io.BytesIO(body),
        )
        raise response

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    actor = ActorContext(user_id="coach_demo", display_name="Coach Demo", roles=["COACH"])
    client = ReviewApiClient("http://127.0.0.1:8081", timeout_s=1)

    with pytest.raises(ReviewApiError) as raised:
        client.command_execute(
            "bulk_add_clips_to_pack",
            {"session_key": "league_cup_arsfc"},
            {"session_key": "league_cup_arsfc"},
            "add all",
            "bad_token",
            "idem_1",
            actor,
            "req_bad",
        )

    assert raised.value.code == "CONFIRMATION_TOKEN_INVALID"
    assert raised.value.message == "Token expired."
    assert raised.value.request_id == "req_bad"
    assert raised.value.details == {"field": "confirmation_token"}


def test_review_api_client_maps_url_errors_to_review_api_unavailable(monkeypatch):
    def fake_urlopen(request, timeout):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    client = ReviewApiClient("http://127.0.0.1:8081", timeout_s=1)
    actor = ActorContext(user_id="coach_demo", display_name="Coach Demo", roles=["COACH"])

    with pytest.raises(ReviewApiUnavailable):
        client.get_me(actor, request_id="req_down")
