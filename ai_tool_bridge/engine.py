"""Three-phase SSE state machine used by bridge applications."""

from __future__ import annotations

import json
import logging
import uuid
from typing import AsyncGenerator

import openai
from openai import OpenAI

from .models import ChatRequest, Message
from .policy import BridgePolicy
from .sse import sse, stream_tokens


def last_tool_result_name(messages: list[Message]) -> str | None:
    """Return the most recent tool result name."""

    for message in reversed(messages):
        if message.tool_result:
            return message.tool_result.name
    return None


def current_turn_tool_result_name(messages: list[Message]) -> str | None:
    """Return the tool result name only when the latest message is a tool result."""

    if messages and messages[-1].tool_result:
        return messages[-1].tool_result.name
    return None


def last_user_text(messages: list[Message]) -> str:
    """Return the most recent non-empty user message."""

    for message in reversed(messages):
        if message.role == "user" and message.content.strip():
            return message.content.strip()
    return ""


def normalize_text(text: str) -> str:
    """Normalize user text for simple keyword matching."""

    normalized = text.strip().lower()
    for token in (" ", "\t", "\r", "\n"):
        normalized = normalized.replace(token, "")
    return normalized


def to_api_messages(system_prompt: str, messages: list[Message]) -> list[dict]:
    """Convert internal chat messages to OpenAI-compatible payloads."""

    api_messages: list[dict] = [{"role": "system", "content": system_prompt}]

    for message in messages:
        if message.tool_call:
            api_messages.append(
                {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": message.tool_call.id,
                            "type": "function",
                            "function": {
                                "name": message.tool_call.name,
                                "arguments": json.dumps(message.tool_call.params or {}, ensure_ascii=False),
                            },
                        }
                    ],
                }
            )
        elif message.tool_result:
            tool_result = message.tool_result
            if tool_result.status == "cancelled":
                content = "The user cancelled the action. Let them know it was cancelled."
            elif tool_result.status == "error":
                content = f"Tool execution failed: {tool_result.result or 'Unknown error'}"
            else:
                content = tool_result.result

            api_messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tool_result.id,
                    "content": content,
                }
            )
        else:
            api_messages.append({"role": message.role, "content": message.content})

    return api_messages


async def chat_stream(
    req: ChatRequest,
    policy: BridgePolicy,
    llm_client: OpenAI,
    model: str,
    logger: logging.Logger,
    request_id: str,
) -> AsyncGenerator[str, None]:
    """Stream chat events for phase-1, chain, and final tool workflows."""

    last_tool = current_turn_tool_result_name(req.messages)

    fast_tool = policy.fast_path_tool_call(req.messages, req.context, last_tool)
    if fast_tool is not None:
        tool_name, params = fast_tool
        tool_id = f"{tool_name}:{uuid.uuid4().hex[:8]}"
        logger.info("[%s] fast-path tool_call: %s id=%s", request_id, tool_name, tool_id)
        yield sse(
            {
                "tool_call": {
                    "id": tool_id,
                    "name": tool_name,
                    "display": policy.get_tool_display(tool_name),
                    "params": params,
                    "requires_confirmation": policy.requires_confirmation(tool_name),
                }
            }
        )
        yield sse("[DONE]")
        return

    fast = policy.fast_path_text(req.messages, req.context, last_tool)
    if fast is not None:
        logger.info("[%s] fast-path triggered", request_id)
        async for chunk in stream_tokens(fast):
            yield chunk
        yield sse("[DONE]")
        return

    nav = policy.two_phase_nav(req.messages, req.context, last_tool)
    if nav is not None:
        brief, nav_event = nav
        logger.info("[%s] two-phase-nav event=%s", request_id, list(nav_event.keys()))
        async for chunk in stream_tokens(brief):
            yield chunk
        yield sse(nav_event)
        yield sse("[DONE]")
        return

    if last_tool in policy.final_tools:
        logger.info("[%s] phase=final summary after %s", request_id, last_tool)
        system_prompt = policy.build_system_prompt(req.context)
        api_messages = to_api_messages(system_prompt, req.messages)
        try:
            from .providers import llm_call as _llm_call

            response = _llm_call(
                llm_client,
                logger,
                model=model,
                max_tokens=1024,
                messages=api_messages,
            )
            summary = response.choices[0].message.content or "The action completed successfully."
            async for chunk in stream_tokens(summary):
                yield chunk
        except (openai.APIStatusError, openai.APIConnectionError, openai.APITimeoutError) as exc:
            logger.error("[%s] llm retries exhausted: %s", request_id, exc)
            yield sse({"error": "llm_error", "message": "The AI service is busy. Please try again shortly."})
        except Exception as exc:
            logger.error("[%s] llm error: %s", request_id, exc)
            yield sse({"error": "llm_error", "message": "The AI service returned an unexpected error."})
        yield sse("[DONE]")
        return

    if last_tool is None:
        logger.info("[%s] phase=1 intent", request_id)
    else:
        logger.info("[%s] phase=chain after %s", request_id, last_tool)

    system_prompt = policy.build_system_prompt(req.context)
    api_messages = to_api_messages(system_prompt, req.messages)

    tool_names = policy.select_tool_names(req.messages, req.context, last_tool)
    tools = policy.get_openai_tools(names=tool_names)
    logger.info("[%s] tool_count=%d tools=%s", request_id, len(tools), [tool["function"]["name"] for tool in tools])

    try:
        from .providers import llm_call as _llm_call

        response = _llm_call(
            llm_client,
            logger,
            model=model,
            max_tokens=1024,
            messages=api_messages,
            tools=tools,
            tool_choice="auto",
        )
    except openai.RateLimitError:
        logger.error("[%s] llm rate limit retries exhausted", request_id)
        yield sse({"error": "llm_error", "message": "The AI service is busy. Please try again shortly."})
        yield sse("[DONE]")
        return
    except Exception as exc:
        logger.error("[%s] llm error: %s", request_id, exc)
        yield sse({"error": "llm_error", "message": "The AI service returned an unexpected error."})
        yield sse("[DONE]")
        return

    choice = response.choices[0]

    if choice.finish_reason == "tool_calls" and choice.message.tool_calls:
        tool_call = choice.message.tool_calls[0]
        tool_name = tool_call.function.name
        event = {
            "tool_call": {
                "id": tool_call.id,
                "name": tool_name,
                "display": policy.get_tool_display(tool_name),
                "params": json.loads(tool_call.function.arguments) if tool_call.function.arguments else {},
                "requires_confirmation": policy.requires_confirmation(tool_name),
            }
        }
        yield sse(event)
        logger.info(
            "[%s] tool_call emitted: %s id=%s confirm=%s",
            request_id,
            tool_name,
            tool_call.id,
            policy.requires_confirmation(tool_name),
        )
        yield sse("[DONE]")
        return

    fallback_tool = policy.fallback_tool_name(req.messages, req.context)
    if fallback_tool is not None:
        fallback_id = f"{fallback_tool}:{uuid.uuid4().hex[:8]}"
        yield sse(
            {
                "tool_call": {
                    "id": fallback_id,
                    "name": fallback_tool,
                    "display": policy.get_tool_display(fallback_tool),
                    "params": {},
                    "requires_confirmation": policy.requires_confirmation(fallback_tool),
                }
            }
        )
        logger.info(
            "[%s] fallback tool_call: %s id=%s confirm=%s",
            request_id,
            fallback_tool,
            fallback_id,
            policy.requires_confirmation(fallback_tool),
        )
        yield sse("[DONE]")
        return

    if not policy.allow_text_response(req.messages, req.context, last_tool):
        yield sse(
            {
                "error": "tool_call_required",
                "message": "The request must resolve to a tool call for this workbench.",
            }
        )
        yield sse("[DONE]")
        return

    answer = choice.message.content or "I do not have an answer for that request yet."
    async for chunk in stream_tokens(answer):
        yield chunk
    yield sse("[DONE]")
