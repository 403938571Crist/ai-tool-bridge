import json
import logging
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from ai_tool_bridge.engine import chat_stream
from ai_tool_bridge.models import ChatRequest, Message
from soccer_command_bridge.soccer_policy import SoccerCoachPolicy
from soccer_command_bridge.soccer_tools import SOCCER_TOOLS


CONTEXT = {
    "session_key": "league_cup_arsfc",
    "current_event_id": "evt_abc123",
    "current_clip_id": "clip_abc123",
    "current_pack_id": "pack_finishing",
    "active_preset": "ALL",
    "visible_count": 14,
    "selected_items": [],
}


async def collect_events(generator):
    events = []
    async for chunk in generator:
        assert chunk.startswith("data: ")
        payload = chunk[len("data: ") :].strip()
        if payload == "[DONE]":
            events.append("[DONE]")
        else:
            events.append(json.loads(payload))
    return events


def make_text_response(text: str):
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                finish_reason="stop",
                message=SimpleNamespace(content=text, tool_calls=None),
            )
        ]
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("text", "name", "params", "requires_confirmation"),
    [
        ("只看射门候选", "set_review_preset", {"preset": "SHOT_CANDIDATES"}, False),
        ("只看抢回球权候选", "set_review_preset", {"preset": "RECOVERY_CANDIDATES"}, False),
        ("找 8 号候选", "set_review_filter", {"number_candidate": "8"}, False),
        ("下一个", "select_clip", {"mode": "NEXT"}, False),
        (
            "把这个片段加入复盘包",
            "add_current_clip_to_pack",
            {
                "event_id": "evt_abc123",
                "clip_id": "clip_abc123",
                "pack_id": "pack_finishing",
            },
            False,
        ),
        (
            "把所有射门候选加入本周复盘包",
            "bulk_add_clips_to_pack",
            {
                "session_key": "league_cup_arsfc",
                "preset": "SHOT_CANDIDATES",
                "pack_id": "pack_finishing",
            },
            True,
        ),
        (
            "把所有抢回球权候选加入本周复盘包",
            "bulk_add_clips_to_pack",
            {
                "session_key": "league_cup_arsfc",
                "preset": "RECOVERY_CANDIDATES",
                "pack_id": "pack_finishing",
            },
            True,
        ),
        ("播放复盘包", "play_review_pack", {"pack_id": "pack_finishing"}, False),
    ],
)
async def test_soccer_fast_paths_emit_expected_tool_calls(text, name, params, requires_confirmation):
    with patch("ai_tool_bridge.providers.llm_call") as mocked_call:
        events = await collect_events(
            chat_stream(
                ChatRequest(messages=[Message(role="user", content=text)], context=CONTEXT),
                SoccerCoachPolicy(),
                llm_client=object(),
                model="test-model",
                logger=logging.getLogger("test.soccer.policy"),
                request_id="req-soccer",
            )
        )

    mocked_call.assert_not_called()
    tool_call = events[0]["tool_call"]
    assert tool_call["name"] == name
    assert tool_call["params"] == params
    assert tool_call["requires_confirmation"] is requires_confirmation
    assert events[-1] == "[DONE]"


def test_soccer_registry_contains_required_tools_and_confirmation_policy():
    required_tools = {
        "set_review_preset",
        "set_review_filter",
        "select_clip",
        "confirm_current_clip",
        "skip_current_clip",
        "flag_current_clip_needs_review",
        "reject_current_clip",
        "confirm_and_add_current_clip_to_pack",
        "add_current_clip_to_pack",
        "bulk_add_clips_to_pack",
        "open_evidence",
        "play_review_pack",
        "export_pack_timecodes",
    }

    assert set(SOCCER_TOOLS) == required_tools
    assert SOCCER_TOOLS["bulk_add_clips_to_pack"].requires_confirmation is True
    assert SOCCER_TOOLS["reject_current_clip"].requires_confirmation is True
    assert SOCCER_TOOLS["set_review_preset"].requires_confirmation is False
    preset_enum = SOCCER_TOOLS["set_review_preset"].params_schema["properties"]["preset"]["enum"]
    assert "RECOVERY_CANDIDATES" in preset_enum
    assert "RECOVERIES" not in preset_enum
    status_enum = SOCCER_TOOLS["set_review_filter"].params_schema["properties"]["statuses"]["items"]["enum"]
    assert "UNREVIEWED" in status_enum
    assert "CANDIDATE" not in status_enum


@pytest.mark.asyncio
async def test_soccer_policy_returns_structured_error_when_llm_does_not_choose_tool():
    with patch("ai_tool_bridge.providers.llm_call", return_value=make_text_response("I would explain this as text.")):
        events = await collect_events(
            chat_stream(
                ChatRequest(messages=[Message(role="user", content="帮我看看这个情况")], context=CONTEXT),
                SoccerCoachPolicy(),
                llm_client=object(),
                model="test-model",
                logger=logging.getLogger("test.soccer.strict"),
                request_id="req-strict",
            )
        )

    assert events[0] == {
        "error": "tool_call_required",
        "message": "The request must resolve to a tool call for this workbench.",
    }
    assert all(not (isinstance(event, dict) and "token" in event) for event in events)
    assert events[-1] == "[DONE]"


def test_system_prompt_preserves_candidate_and_anonymous_boundaries():
    prompt = SoccerCoachPolicy().build_system_prompt(CONTEXT)

    assert "Return tool calls" in prompt
    assert "You are only a command layer for a coach review workbench." in prompt
    assert "You do not analyze video, identify players, query a knowledge base, or create reports." in prompt
    assert "Never call tools outside the review workflow." in prompt
    assert "Never claim real player identity" in prompt
    assert "candidate event" in prompt
    assert "anonymous track" in prompt
    assert "league_cup_arsfc" in prompt
