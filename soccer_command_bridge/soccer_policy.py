"""Policy implementation for the soccer coach command bridge."""

from __future__ import annotations

import re
from typing import Any

from ai_tool_bridge.engine import last_user_text, normalize_text
from ai_tool_bridge.policy import BridgePolicy

from soccer_command_bridge.soccer_tools import SOCCER_TOOLS


def _context_value(context: dict[str, Any], key: str, default: str) -> str:
    value = context.get(key)
    return str(value) if value else default


def _current_event_params(context: dict[str, Any]) -> dict:
    return {"event_id": _context_value(context, "current_event_id", "CURRENT_EVENT")}


def _current_clip_pack_params(context: dict[str, Any]) -> dict:
    return {
        "event_id": _context_value(context, "current_event_id", "CURRENT_EVENT"),
        "clip_id": _context_value(context, "current_clip_id", "CURRENT_CLIP"),
        "pack_id": _context_value(context, "current_pack_id", "CURRENT_PACK"),
    }


def _number_candidate(text: str) -> str | None:
    match = re.search(r"(?:找|看|筛选)?\s*#?\s*(\d{1,3})\s*号(?:码)?(?:候选)?", text)
    return match.group(1) if match else None


class SoccerCoachPolicy(BridgePolicy):
    registry = SOCCER_TOOLS

    def allow_text_response(self, messages, context, last_tool: str | None) -> bool:
        del messages, context, last_tool
        return False

    def build_system_prompt(self, context: dict | None) -> str:
        context = context or {}
        tool_list = ", ".join(self.registry.keys())
        session_key = context.get("session_key", "unknown-session")
        current_event_id = context.get("current_event_id", "none")
        current_clip_id = context.get("current_clip_id", "none")
        current_pack_id = context.get("current_pack_id", "CURRENT_PACK")
        active_preset = context.get("active_preset", "ALL")
        visible_count = context.get("visible_count", context.get("selection_count", "unknown"))
        return (
            "You are only a command layer for a coach review workbench.\n"
            "You do not analyze video, identify players, query a knowledge base, or create reports.\n"
            "Use candidate event, jersey number candidate, anonymous track.\n"
            "Never call tools outside the review workflow.\n"
            "Return tool calls, not free-form instructions, when the user asks to operate the workbench.\n"
            "Never claim real player identity. Use candidate event, jersey number candidate, anonymous track.\n"
            "Bulk operations require confirmation.\n"
            f"Session key: {session_key}\n"
            f"Current candidate event: {current_event_id}\n"
            f"Current candidate clip: {current_clip_id}\n"
            f"Current review pack: {current_pack_id}\n"
            f"Active preset: {active_preset}\n"
            f"Visible candidate count: {visible_count}\n"
            f"Available tools: {tool_list}\n"
            "Rules:\n"
            "- If the user says this clip or current clip, use current_event_id and current_clip_id from context.\n"
            "- If the user says this review pack, current review pack, or this week's review pack, use current_pack_id from context.\n"
            "- Use set_review_preset for simple preset filters.\n"
            "- Use set_review_filter for jersey number candidate, team, anonymous long_id, status, and time filters.\n"
            "- Use bulk_add_clips_to_pack only for all/bulk operations and keep requires_confirmation true through the registry.\n"
            "- Emit review workflow tool calls only; execution happens through /tool/execute and soccer-review-server.\n"
        )

    def fast_path_tool_call(self, messages, context, last_tool: str | None) -> tuple[str, dict] | None:
        del last_tool
        context = context or {}
        raw_text = last_user_text(messages)
        text = normalize_text(raw_text)

        if text in {"下一个", "下一条", "下个", "next"}:
            return "select_clip", {"mode": "NEXT"}
        if text in {"上一个", "上一条", "上个", "previous", "prev"}:
            return "select_clip", {"mode": "PREVIOUS"}
        if text in {"当前", "当前片段", "这个片段"}:
            return "select_clip", {"mode": "CURRENT"}

        if "只看射门" in text or text in {"射门候选", "shotcandidates"}:
            return "set_review_preset", {"preset": "SHOT_CANDIDATES"}
        if "只看抢回" in text or "只看夺回" in text or "recoveries" in text:
            return "set_review_preset", {"preset": "RECOVERY_CANDIDATES"}
        if "只看需要复核" in text:
            return "set_review_preset", {"preset": "NEEDS_REVIEW"}
        if "只看已确认" in text:
            return "set_review_preset", {"preset": "CONFIRMED"}
        if "只看复盘包" in text or "只看包内" in text:
            return "set_review_preset", {"preset": "IN_PACK"}
        if text in {"全部", "全部候选", "显示全部", "all"}:
            return "set_review_preset", {"preset": "ALL"}

        number = _number_candidate(raw_text)
        if number is not None:
            return "set_review_filter", {"number_candidate": number}

        if "播放复盘包" in text or "播放当前复盘包" in text or "播放本周复盘包" in text:
            return "play_review_pack", {"pack_id": _context_value(context, "current_pack_id", "CURRENT_PACK")}

        if ("所有" in text or "全部" in text) and "加入" in text and "复盘包" in text:
            params = {
                "session_key": _context_value(context, "session_key", "CURRENT_SESSION"),
                "pack_id": _context_value(context, "current_pack_id", "CURRENT_PACK"),
            }
            if "射门" in text:
                params["preset"] = "SHOT_CANDIDATES"
            elif "抢回" in text or "夺回" in text:
                params["preset"] = "RECOVERY_CANDIDATES"
            else:
                params["preset"] = str(context.get("active_preset") or "ALL")
            return "bulk_add_clips_to_pack", params

        if "确认" in text and "加入" in text and "复盘包" in text:
            return "confirm_and_add_current_clip_to_pack", _current_clip_pack_params(context)
        if "加入复盘包" in text or "加进复盘包" in text or "放进复盘包" in text:
            return "add_current_clip_to_pack", _current_clip_pack_params(context)

        if "打开证据" in text or "查看证据" in text or "看证据" in text:
            return "open_evidence", _current_event_params(context)
        if "确认" in text and "候选" in text or text in {"确认", "确认当前", "确认这个片段"}:
            return "confirm_current_clip", _current_event_params(context)
        if text in {"跳过", "跳过当前", "跳过这个片段"}:
            return "skip_current_clip", _current_event_params(context)
        if "需要复核" in text or "标记复核" in text:
            return "flag_current_clip_needs_review", _current_event_params(context)
        if text in {"拒绝", "拒绝当前", "拒绝这个片段"}:
            return "reject_current_clip", _current_event_params(context)

        if "导出复盘包" in text or "导出时间码" in text:
            output_format = "CSV" if "csv" in text else "JSON"
            return "export_pack_timecodes", {
                "pack_id": _context_value(context, "current_pack_id", "CURRENT_PACK"),
                "format": output_format,
            }

        return None

    def fallback_tool_name(self, messages, context) -> str | None:
        text = normalize_text(last_user_text(messages))
        if "播放复盘包" in text:
            return "play_review_pack"
        if "射门候选" in text:
            return "set_review_preset"
        return None
