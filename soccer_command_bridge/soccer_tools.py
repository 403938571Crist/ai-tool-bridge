"""Tool registry for the soccer coach command bridge."""

from __future__ import annotations

from ai_tool_bridge.registry import ToolMeta


PRESET_VALUES = ["ALL", "SHOT_CANDIDATES", "PASS_CANDIDATES", "RECOVERY_CANDIDATES", "NEEDS_REVIEW", "CONFIRMED", "IN_PACK"]
REVIEW_STATUSES = ["UNREVIEWED", "CONFIRMED", "REJECTED", "NEEDS_REVIEW", "SKIPPED"]
SELECT_MODES = ["CURRENT", "NEXT", "PREVIOUS", "FIRST_MATCH", "BY_EVENT_ID", "BY_CLIP_ID"]


SOCCER_TOOLS = {
    "set_review_preset": ToolMeta(
        name="set_review_preset",
        display="Set Review Preset",
        description="Set a safe preset for candidate review filtering, such as shot candidates or items already in a review pack.",
        params_schema={
            "type": "object",
            "properties": {
                "preset": {"type": "string", "enum": PRESET_VALUES},
            },
            "required": ["preset"],
        },
        requires_confirmation=False,
    ),
    "set_review_filter": ToolMeta(
        name="set_review_filter",
        display="Set Review Filter",
        description="Set advanced candidate filters using event type, review status, team color, jersey number candidate, anonymous long_id, time range, or pack membership.",
        params_schema={
            "type": "object",
            "properties": {
                "event_types": {"type": "array", "items": {"type": "string"}},
                "statuses": {"type": "array", "items": {"type": "string", "enum": REVIEW_STATUSES}},
                "team": {"type": "string"},
                "number_candidate": {"type": "string"},
                "long_id": {"type": "integer"},
                "from_s": {"type": "number"},
                "to_s": {"type": "number"},
                "in_pack_only": {"type": "boolean"},
            },
            "required": [],
        },
        requires_confirmation=False,
    ),
    "select_clip": ToolMeta(
        name="select_clip",
        display="Select Clip",
        description="Select the current, next, previous, first matching, event-id, or clip-id candidate clip.",
        params_schema={
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": SELECT_MODES},
                "event_id": {"type": "string"},
                "clip_id": {"type": "string"},
            },
            "required": ["mode"],
        },
        requires_confirmation=False,
    ),
    "confirm_current_clip": ToolMeta(
        name="confirm_current_clip",
        display="Confirm Candidate Clip",
        description="Mark the current candidate event as coach-confirmed without claiming player identity.",
        params_schema={
            "type": "object",
            "properties": {
                "event_id": {"type": "string"},
                "note": {"type": "string"},
                "tags": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["event_id"],
        },
        requires_confirmation=False,
    ),
    "skip_current_clip": ToolMeta(
        name="skip_current_clip",
        display="Skip Candidate Clip",
        description="Skip the current candidate event in the coach review workflow.",
        params_schema={
            "type": "object",
            "properties": {
                "event_id": {"type": "string"},
                "note": {"type": "string"},
            },
            "required": ["event_id"],
        },
        requires_confirmation=False,
    ),
    "flag_current_clip_needs_review": ToolMeta(
        name="flag_current_clip_needs_review",
        display="Flag Needs Review",
        description="Flag the current candidate event for later coach review.",
        params_schema={
            "type": "object",
            "properties": {
                "event_id": {"type": "string"},
                "note": {"type": "string"},
                "tags": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["event_id"],
        },
        requires_confirmation=False,
    ),
    "reject_current_clip": ToolMeta(
        name="reject_current_clip",
        display="Reject Candidate Clip",
        description="Reject the current candidate event. This is destructive review state and must be confirmed.",
        params_schema={
            "type": "object",
            "properties": {
                "event_id": {"type": "string"},
                "note": {"type": "string"},
            },
            "required": ["event_id"],
        },
        requires_confirmation=True,
    ),
    "confirm_and_add_current_clip_to_pack": ToolMeta(
        name="confirm_and_add_current_clip_to_pack",
        display="Confirm And Add To Pack",
        description="Confirm the current candidate event and add its clip to the current review pack.",
        params_schema={
            "type": "object",
            "properties": {
                "event_id": {"type": "string"},
                "clip_id": {"type": "string"},
                "pack_id": {"type": "string"},
                "title": {"type": "string"},
                "note": {"type": "string"},
            },
            "required": ["event_id", "clip_id", "pack_id"],
        },
        requires_confirmation=False,
    ),
    "add_current_clip_to_pack": ToolMeta(
        name="add_current_clip_to_pack",
        display="Add Clip To Review Pack",
        description="Add the current candidate clip to the current review pack without changing review state.",
        params_schema={
            "type": "object",
            "properties": {
                "event_id": {"type": "string"},
                "clip_id": {"type": "string"},
                "pack_id": {"type": "string"},
                "title": {"type": "string"},
                "note": {"type": "string"},
            },
            "required": ["event_id", "clip_id", "pack_id"],
        },
        requires_confirmation=False,
    ),
    "bulk_add_clips_to_pack": ToolMeta(
        name="bulk_add_clips_to_pack",
        display="Bulk Add Clips To Pack",
        description="Bulk-add candidate clips to a review pack. The frontend must preview and confirm before writing.",
        params_schema={
            "type": "object",
            "properties": {
                "session_key": {"type": "string"},
                "preset": {"type": "string", "enum": PRESET_VALUES},
                "filter": {"type": "object"},
                "pack_id": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1},
            },
            "required": ["session_key", "pack_id"],
        },
        requires_confirmation=True,
    ),
    "open_evidence": ToolMeta(
        name="open_evidence",
        display="Open Evidence",
        description="Open evidence for the current candidate event without claiming real player identity.",
        params_schema={
            "type": "object",
            "properties": {"event_id": {"type": "string"}},
            "required": ["event_id"],
        },
        requires_confirmation=False,
    ),
    "play_review_pack": ToolMeta(
        name="play_review_pack",
        display="Play Review Pack",
        description="Open review-pack playback for the current pack.",
        params_schema={
            "type": "object",
            "properties": {"pack_id": {"type": "string"}},
            "required": ["pack_id"],
        },
        requires_confirmation=False,
    ),
    "export_pack_timecodes": ToolMeta(
        name="export_pack_timecodes",
        display="Export Pack Timecodes",
        description="Export review-pack timecodes as JSON or CSV descriptors.",
        params_schema={
            "type": "object",
            "properties": {
                "pack_id": {"type": "string"},
                "format": {"type": "string", "enum": ["JSON", "CSV"]},
            },
            "required": ["pack_id", "format"],
        },
        requires_confirmation=False,
    ),
}
