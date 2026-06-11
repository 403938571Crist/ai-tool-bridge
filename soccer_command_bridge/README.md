# Soccer Coach Command Bridge

This package adapts the bridge core for the coach review workbench.

It converts coach natural language into structured `tool_call` events for the frontend. It also exposes `/tool/execute`, which forwards supported commands to `soccer-review-server` review APIs. It does not write a database directly, call `soccer-video-server`, parse video artifacts, or identify real players.

## Run

From the repository root:

```bash
python -m soccer_command_bridge.main
```

Default URL:

```text
http://127.0.0.1:8090
```

Health:

```bash
curl http://127.0.0.1:8090/health
```

## Chat Contract

The frontend posts to `/chat` with the current workbench context:

```json
{
  "messages": [
    { "role": "user", "content": "只看射门候选" }
  ],
  "context": {
    "session_key": "league_cup_arsfc",
    "current_event_id": "evt_abc123",
    "current_clip_id": "clip_abc123",
    "current_pack_id": "pack_finishing",
    "active_preset": "ALL",
    "visible_count": 14,
    "selected_items": []
  }
}
```

The bridge streams SSE. A deterministic command returns a `tool_call` event such as:

```json
{
  "tool_call": {
    "name": "set_review_preset",
    "display": "Set Review Preset",
    "params": {
      "preset": "SHOT_CANDIDATES"
    },
    "requires_confirmation": false
  }
}
```

For this soccer workbench, plain assistant text is disabled. If a request cannot resolve to a tool call, the bridge returns a structured SSE error instead of streaming natural-language tokens. `/chat` propagates or generates `X-Request-Id`.

## Tool Execute Contract

The frontend posts tool calls to `/tool/execute`:

```json
{
  "tool": "add_current_clip_to_pack",
  "params": {
    "event_id": "evt_abc123",
    "clip_id": "clip_abc123",
    "pack_id": "pack_finishing"
  },
  "context": {
    "session_key": "league_cup_arsfc",
    "actor": {
      "user_id": "coach_demo",
      "display_name": "Coach Demo",
      "roles": ["COACH"]
    }
  },
  "command_text": "把这个片段加入复盘包",
  "confirmation_token": null,
  "idempotency_key": "idem_coach_demo_evt_abc123_add_pack"
}
```

Write tools require `context.actor`. The bridge forwards actor identity as `X-Actor-Id`, `X-Actor-Name`, and `X-Actor-Roles`; it also propagates `X-Request-Id` and `Idempotency-Key` to review-server when present. Confirmation-required tools return `preview_id`, `confirmation_token`, `expires_at`, and `affected_items` from review-server. The legacy `confirmed` boolean may be accepted for old callers, but it is ignored as a confirmation authority; `confirmation_token` is required. Unavailable review-server calls map to `REVIEW_API_UNAVAILABLE`.

## Integration Boundary

- The frontend executes `tool_call` results.
- `soccer-review-server` remains the owner of review state and review packs.
- `/tool/execute` calls only `soccer-review-server` review APIs configured by `review_api_base_url`.
- Bulk operations return `requires_confirmation=true` so the frontend can preview before writing.
- All prompt and tool descriptions use candidate, jersey number candidate, and anonymous track language.
