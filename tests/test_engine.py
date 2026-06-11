import json
import logging
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from ai_tool_bridge.engine import chat_stream, normalize_text, to_api_messages
from ai_tool_bridge.models import ChatRequest, Message, ToolCallMsg, ToolResultMsg
from ai_tool_bridge.policy import BridgePolicy
from ai_tool_bridge.registry import ToolMeta


class MockPolicy(BridgePolicy):
    registry = {
        "example_tool": ToolMeta(
            name="example_tool",
            display="Example Tool",
            description="An example tool.",
            requires_confirmation=False,
        ),
        "confirm_tool": ToolMeta(
            name="confirm_tool",
            display="Confirm Tool",
            description="A tool that requires confirmation.",
        ),
    }
    final_tools = {"example_tool"}
    chain_tools = {"confirm_tool"}

    def build_system_prompt(self, context: dict | None) -> str:
        return f"system context={context!r}"

    def fallback_tool_name(self, messages, context) -> str | None:
        text = messages[-1].content.lower() if messages else ""
        if "export" in text:
            return "example_tool"
        return None


class FastToolPolicy(MockPolicy):
    def fast_path_tool_call(self, messages, context, last_tool):
        if messages and "fast" in messages[-1].content.lower():
            return "confirm_tool", {"value": "direct"}
        return None


def make_tool_response(name: str, tool_id: str = "call_1", arguments: str = '{"value":"ok"}'):
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                finish_reason="tool_calls",
                message=SimpleNamespace(
                    content=None,
                    tool_calls=[
                        SimpleNamespace(
                            id=tool_id,
                            function=SimpleNamespace(name=name, arguments=arguments),
                        )
                    ],
                ),
            )
        ]
    )


def make_text_response(text: str):
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                finish_reason="stop",
                message=SimpleNamespace(content=text, tool_calls=None),
            )
        ]
    )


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


@pytest.mark.asyncio
async def test_phase1_emits_tool_call():
    with patch("ai_tool_bridge.providers.llm_call", return_value=make_tool_response("confirm_tool", "call_123")):
        events = await collect_events(
            chat_stream(
                ChatRequest(messages=[Message(role="user", content="Please do the write action")]),
                MockPolicy(),
                llm_client=object(),
                model="test-model",
                logger=logging.getLogger("test.phase1"),
                request_id="req-1",
            )
        )

    tool_events = [event for event in events if isinstance(event, dict) and "tool_call" in event]
    assert len(tool_events) == 1
    assert tool_events[0]["tool_call"]["name"] == "confirm_tool"
    assert tool_events[0]["tool_call"]["requires_confirmation"] is True
    assert events[-1] == "[DONE]"


@pytest.mark.asyncio
async def test_fast_path_tool_call_emits_structured_tool_without_llm():
    with patch("ai_tool_bridge.providers.llm_call") as mocked_call:
        events = await collect_events(
            chat_stream(
                ChatRequest(messages=[Message(role="user", content="use the fast route")]),
                FastToolPolicy(),
                llm_client=object(),
                model="test-model",
                logger=logging.getLogger("test.fast.tool"),
                request_id="req-fast",
            )
        )

    mocked_call.assert_not_called()
    assert events[0]["tool_call"]["name"] == "confirm_tool"
    assert events[0]["tool_call"]["params"] == {"value": "direct"}
    assert events[0]["tool_call"]["display"] == "Confirm Tool"
    assert events[0]["tool_call"]["requires_confirmation"] is True
    assert events[-1] == "[DONE]"


@pytest.mark.asyncio
async def test_chain_phase_keeps_tools_enabled():
    request = ChatRequest(
        messages=[
            Message(role="user", content="start"),
            Message(
                role="assistant",
                tool_call=ToolCallMsg(id="call_1", name="confirm_tool", display="Confirm Tool", params={}),
            ),
            Message(
                role="tool",
                tool_result=ToolResultMsg(id="call_1", name="confirm_tool", status="ok", result="done"),
            ),
        ]
    )
    with patch("ai_tool_bridge.providers.llm_call", return_value=make_tool_response("example_tool", "call_2")) as mocked_call:
        events = await collect_events(
            chat_stream(
                request,
                MockPolicy(),
                llm_client=object(),
                model="test-model",
                logger=logging.getLogger("test.chain"),
                request_id="req-2",
            )
        )

    assert mocked_call.call_args.kwargs["tools"]
    assert events[0]["tool_call"]["name"] == "example_tool"
    assert events[-1] == "[DONE]"


@pytest.mark.asyncio
async def test_final_phase_streams_summary_without_tools():
    request = ChatRequest(
        messages=[
            Message(role="user", content="start"),
            Message(
                role="assistant",
                tool_call=ToolCallMsg(id="call_1", name="example_tool", display="Example Tool", params={}),
            ),
            Message(
                role="tool",
                tool_result=ToolResultMsg(id="call_1", name="example_tool", status="ok", result="done"),
            ),
        ]
    )
    with patch("ai_tool_bridge.providers.llm_call", return_value=make_text_response("Summary complete.")) as mocked_call:
        events = await collect_events(
            chat_stream(
                request,
                MockPolicy(),
                llm_client=object(),
                model="test-model",
                logger=logging.getLogger("test.final"),
                request_id="req-3",
            )
        )

    assert "tools" not in mocked_call.call_args.kwargs
    token_text = "".join(event["token"] for event in events if isinstance(event, dict) and "token" in event)
    assert token_text == "Summary complete."
    assert events[-1] == "[DONE]"


@pytest.mark.asyncio
async def test_fallback_can_trigger_after_previous_tool_history():
    request = ChatRequest(
        messages=[
            Message(role="user", content="start"),
            Message(
                role="assistant",
                tool_call=ToolCallMsg(id="call_1", name="confirm_tool", display="Confirm Tool", params={}),
            ),
            Message(
                role="tool",
                tool_result=ToolResultMsg(id="call_1", name="confirm_tool", status="ok", result="done"),
            ),
            Message(role="user", content="please export now"),
        ]
    )
    with patch("ai_tool_bridge.providers.llm_call", return_value=make_text_response("Done.")):
        events = await collect_events(
            chat_stream(
                request,
                MockPolicy(),
                llm_client=object(),
                model="test-model",
                logger=logging.getLogger("test.fallback.chain"),
                request_id="req-4",
            )
        )

    assert events[0]["tool_call"]["name"] == "example_tool"
    assert events[-1] == "[DONE]"


@pytest.mark.asyncio
async def test_new_user_turn_after_final_tool_does_not_force_summary_mode():
    request = ChatRequest(
        messages=[
            Message(role="user", content="start"),
            Message(
                role="assistant",
                tool_call=ToolCallMsg(id="call_1", name="example_tool", display="Example Tool", params={}),
            ),
            Message(
                role="tool",
                tool_result=ToolResultMsg(id="call_1", name="example_tool", status="ok", result="done"),
            ),
            Message(role="user", content="please export now"),
        ]
    )
    with patch("ai_tool_bridge.providers.llm_call", return_value=make_tool_response("confirm_tool", "call_2")) as mocked_call:
        events = await collect_events(
            chat_stream(
                request,
                MockPolicy(),
                llm_client=object(),
                model="test-model",
                logger=logging.getLogger("test.new.turn.after.final"),
                request_id="req-5",
            )
        )

    assert "tools" in mocked_call.call_args.kwargs
    assert events[0]["tool_call"]["name"] == "confirm_tool"
    assert events[-1] == "[DONE]"


def test_to_api_messages_serializes_tool_calls_and_results():
    api_messages = to_api_messages(
        "system prompt",
        [
            Message(role="user", content="hello"),
            Message(
                role="assistant",
                tool_call=ToolCallMsg(id="call_1", name="example_tool", display="Example Tool", params={"value": "x"}),
            ),
            Message(
                role="tool",
                tool_result=ToolResultMsg(id="call_1", name="example_tool", status="error", result="bad input"),
            ),
        ],
    )

    assert api_messages[0]["role"] == "system"
    assert api_messages[3]["role"] == "tool"
    assert api_messages[3]["content"] == "Tool execution failed: bad input"
    assert json.loads(api_messages[2]["tool_calls"][0]["function"]["arguments"]) == {"value": "x"}


def test_tool_result_model_preserves_refresh_hint():
    result = ToolResultMsg(
        id="call_1",
        name="example_tool",
        status="ok",
        result="done",
        refresh_hint={"feed": True, "packs": False},
    )

    assert result.refresh_hint == {"feed": True, "packs": False}


def test_normalize_text_removes_whitespace_and_lowercases():
    assert normalize_text("  Hello \n World\t") == "helloworld"
