"""Tool execution layer for soccer coach commands."""

from __future__ import annotations

import uuid
from typing import Any

from soccer_command_bridge.review_api import ActorContext, ReviewApiError, ReviewApiUnavailable
from soccer_command_bridge.soccer_tools import SOCCER_TOOLS


DECISION_TO_STATUS = {
    "confirm_current_clip": ("CONFIRMED", "已确认候选片段。"),
    "skip_current_clip": ("SKIPPED", "已跳过候选片段。"),
    "flag_current_clip_needs_review": ("NEEDS_REVIEW", "已标记为需要复核。"),
    "reject_current_clip": ("REJECTED", "已拒绝候选片段。"),
}


def execute_tool(
    review_client,
    tool: str,
    params: dict[str, Any] | None,
    context: dict[str, Any] | None,
    command_text: str | None = None,
    confirmation_token: str | None = None,
    idempotency_key: str | None = None,
    request_id: str | None = None,
    expected_version: int | None = None,
    confirmed: bool | None = None,
) -> dict:
    """Execute a tool under the review workflow boundary.

    `confirmed` is accepted only for backward compatibility. The contract uses
    `confirmation_token`, owned by soccer-review-server, as the authority.
    """

    del confirmed
    params = params or {}
    context = context or {}
    request_id = request_id or f"req_{uuid.uuid4().hex}"
    effective_idempotency_key = idempotency_key or optional_str(params.get("idempotency_key"))

    try:
        if tool in {"set_review_preset", "set_review_filter"}:
            return ok(tool, "已更新候选筛选。", params, {"feed": True}, request_id)
        if tool == "select_clip":
            return ok(tool, "已选择候选片段。", params, {"selected_event_id": params.get("event_id")}, request_id)
        if tool == "open_evidence":
            return ok(tool, "已打开证据面板。", params, {"selected_event_id": params.get("event_id")}, request_id)

        actor = ActorContext.from_context(context)
        if actor is None:
            return error(tool, "AUTH_REQUIRED", "Actor context is required for this tool.", request_id)

        if requires_confirmation(tool, params):
            if not confirmation_token:
                result = review_client.command_preview(
                    tool,
                    params,
                    context,
                    command_text,
                    effective_idempotency_key,
                    actor,
                    request_id,
                )
                return preview_from_review(tool, result, request_id)
            result = review_client.command_execute(
                tool,
                params,
                context,
                command_text,
                confirmation_token,
                effective_idempotency_key,
                actor,
                request_id,
                expected_version,
            )
            return command_result(tool, result, default_refresh_hint(tool, params), request_id)

        if tool in DECISION_TO_STATUS:
            return execute_decision(
                review_client,
                tool,
                params,
                actor,
                request_id,
                effective_idempotency_key,
                expected_version,
            )
        if tool == "confirm_and_add_current_clip_to_pack":
            decision_payload = decision_payload_for("CONFIRMED", params, effective_idempotency_key, expected_version)
            decision = review_client.create_decision(
                required(params, "event_id"),
                decision_payload,
                actor,
                request_id,
                effective_idempotency_key,
            )
            pack_item = review_client.add_pack_item(
                required(params, "pack_id"),
                pack_item_payload(params, effective_idempotency_key),
                actor,
                request_id,
                effective_idempotency_key,
            )
            return ok(
                tool,
                "已确认并加入复盘包。",
                {"decision": decision, "pack_item": pack_item},
                {"feed": True, "packs": True, "selected_event_id": required(params, "event_id")},
                request_id,
            )
        if tool == "add_current_clip_to_pack":
            pack_item = review_client.add_pack_item(
                required(params, "pack_id"),
                pack_item_payload(params, effective_idempotency_key),
                actor,
                request_id,
                effective_idempotency_key,
            )
            return ok(
                tool,
                "已加入复盘包。",
                pack_item,
                {"feed": True, "packs": True, "selected_event_id": required(params, "event_id")},
                request_id,
            )
        if tool == "play_review_pack":
            playback = review_client.get_pack_playback(required(params, "pack_id"), actor, request_id)
            return ok(
                tool,
                "已打开复盘包播放。",
                playback,
                {"packs": True, "selected_pack_id": required(params, "pack_id")},
                request_id,
            )
        if tool == "export_pack_timecodes":
            exported = review_client.export_pack_timecodes(
                required(params, "pack_id"),
                params.get("format", "JSON"),
                actor,
                request_id,
            )
            return ok(tool, "已导出复盘包时间码。", {"export": exported}, {"packs": False}, request_id)
        return error(tool, "VALIDATION_ERROR", "Unsupported tool.", request_id, {"tool": tool})
    except ReviewApiUnavailable:
        return error(tool, "REVIEW_API_UNAVAILABLE", "soccer-review-server is unavailable.", request_id)
    except ReviewApiError as exc:
        return error(
            tool,
            exc.code,
            exc.message,
            exc.request_id or request_id,
            exc.details,
        )
    except KeyError as exc:
        return error(tool, "VALIDATION_ERROR", f"Missing required parameter: {exc.args[0]}", request_id, {"field": exc.args[0]})


def execute_decision(
    review_client,
    tool: str,
    params: dict[str, Any],
    actor: ActorContext,
    request_id: str,
    idempotency_key: str | None,
    expected_version: int | None,
) -> dict:
    decision, summary = DECISION_TO_STATUS[tool]
    event_id = required(params, "event_id")
    result = review_client.create_decision(
        event_id,
        decision_payload_for(decision, params, idempotency_key, expected_version),
        actor,
        request_id,
        idempotency_key,
    )
    return ok(tool, summary, result, {"feed": True, "packs": False, "selected_event_id": event_id}, request_id)


def decision_payload_for(
    decision: str,
    params: dict[str, Any],
    idempotency_key: str | None,
    expected_version: int | None,
) -> dict[str, Any]:
    payload = prune_none(
        {
            "decision": decision,
            "note": params.get("note"),
            "tags": params.get("tags", []),
            "expected_version": expected_version if expected_version is not None else params.get("expected_version"),
            "idempotency_key": idempotency_key,
        }
    )
    return payload


def pack_item_payload(params: dict[str, Any], idempotency_key: str | None) -> dict[str, Any]:
    payload = prune_none(
        {
            "clip_id": required(params, "clip_id"),
            "event_id": required(params, "event_id"),
            "title": params.get("title"),
            "note": params.get("note"),
            "start_s": params.get("start_s"),
            "end_s": params.get("end_s"),
            "sort_order": params.get("sort_order"),
            "idempotency_key": idempotency_key,
        }
    )
    return payload


def requires_confirmation(tool: str, params: dict[str, Any]) -> bool:
    try:
        if int(params.get("limit", 1) or 1) > 1:
            return True
    except (TypeError, ValueError):
        return True
    meta = SOCCER_TOOLS.get(tool)
    return meta.requires_confirmation if meta else True


def required(params: dict[str, Any], key: str) -> Any:
    value = params.get(key)
    if value is None or value == "":
        raise KeyError(key)
    return value


def ok(tool: str, summary: str, data: Any, refresh_hint: dict[str, Any], request_id: str) -> dict:
    return {
        "status": "ok",
        "tool": tool,
        "summary": summary,
        "data": data,
        "request_id": request_id,
        "refresh_hint": prune_none(refresh_hint),
    }


def preview_from_review(tool: str, result: dict[str, Any], request_id: str) -> dict:
    response_request_id = str(result.get("request_id") or request_id)
    return {
        "status": "preview",
        "tool": tool,
        "requires_confirmation": bool(result.get("requires_confirmation", True)),
        "summary": result.get("summary", "请确认该操作。"),
        "affected_items": result.get("affected_items", []),
        "preview_id": result.get("preview_id"),
        "confirmation_token": result.get("confirmation_token"),
        "expires_at": result.get("expires_at"),
        "request_id": response_request_id,
        "refresh_hint": result.get("refresh_hint") or {"feed": False, "packs": False},
    }


def command_result(tool: str, result: dict[str, Any], refresh_hint: dict[str, Any], request_id: str) -> dict:
    response_request_id = str(result.get("request_id") or request_id)
    return {
        "status": result.get("status", "ok"),
        "tool": result.get("tool", tool),
        "summary": result.get("summary", "操作已完成。"),
        "data": result.get("data", result),
        "audit_id": result.get("audit_id"),
        "request_id": response_request_id,
        "refresh_hint": result.get("refresh_hint") or refresh_hint,
    }


def error(tool: str, code: str, message: str, request_id: str, details: dict[str, Any] | None = None) -> dict:
    return {
        "status": "error",
        "tool": tool,
        "error": {"code": code, "message": message, "request_id": request_id, "details": details or {}},
        "request_id": request_id,
        "refresh_hint": {},
    }


def default_refresh_hint(tool: str, params: dict[str, Any]) -> dict[str, Any]:
    if tool == "bulk_add_clips_to_pack":
        return {"feed": True, "packs": True}
    if tool == "reject_current_clip":
        return {"feed": True, "packs": False, "selected_event_id": params.get("event_id")}
    if tool == "add_current_clip_to_pack":
        return {"feed": True, "packs": True, "selected_event_id": params.get("event_id")}
    return {"feed": True, "packs": False}


def optional_str(value: Any) -> str | None:
    if value is None or value == "":
        return None
    return str(value)


def prune_none(values: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in values.items() if value is not None}
