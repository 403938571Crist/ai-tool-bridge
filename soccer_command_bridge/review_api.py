"""HTTP client for soccer-review-server."""

from __future__ import annotations

import json
import socket
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any


class ReviewApiUnavailable(RuntimeError):
    """Raised when soccer-review-server cannot be reached."""


class ReviewApiError(RuntimeError):
    """Raised when soccer-review-server returns a structured API error."""

    def __init__(
        self,
        code: str,
        message: str,
        request_id: str | None,
        details: dict[str, Any] | None = None,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.request_id = request_id
        self.details = details or {}
        self.status_code = status_code


@dataclass(frozen=True)
class ActorContext:
    user_id: str
    display_name: str
    roles: list[str]

    @classmethod
    def from_context(cls, context: dict[str, Any] | None) -> "ActorContext | None":
        actor = (context or {}).get("actor") or {}
        user_id = actor.get("user_id")
        display_name = actor.get("display_name")
        roles = actor.get("roles")
        if not user_id or not display_name or not isinstance(roles, list) or not roles:
            return None
        return cls(user_id=str(user_id), display_name=str(display_name), roles=[str(role) for role in roles])

    def headers(self) -> dict[str, str]:
        return {
            "X-Actor-Id": self.user_id,
            "X-Actor-Name": self.display_name,
            "X-Actor-Roles": ",".join(self.roles),
        }


class ReviewApiClient:
    """Small JSON client scoped to soccer-review-server review APIs."""

    def __init__(self, base_url: str, timeout_s: float = 10.0) -> None:
        normalized = base_url.rstrip("/")
        parsed = urllib.parse.urlparse(normalized)
        if parsed.port == 8080:
            raise ValueError("review_api_base_url must point to soccer-review-server, not soccer-video-server.")
        self.base_url = normalized if normalized.endswith("/api/v1") else f"{normalized}/api/v1"
        self.timeout_s = timeout_s

    def get_me(self, actor: ActorContext, request_id: str | None = None) -> dict[str, Any]:
        return self._request("GET", "/auth/me", actor=actor, request_id=request_id)

    def create_decision(
        self,
        event_id: str,
        payload: dict[str, Any],
        actor: ActorContext,
        request_id: str,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/review/events/{urllib.parse.quote(event_id)}/decision",
            payload,
            actor,
            request_id=request_id,
            idempotency_key=idempotency_key,
        )

    def add_pack_item(
        self,
        pack_id: str,
        payload: dict[str, Any],
        actor: ActorContext,
        request_id: str,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/review/packs/{urllib.parse.quote(pack_id)}/items",
            payload,
            actor,
            request_id=request_id,
            idempotency_key=idempotency_key,
        )

    def command_preview(
        self,
        tool: str,
        params: dict[str, Any],
        context: dict[str, Any],
        command_text: str | None,
        idempotency_key: str | None,
        actor: ActorContext,
        request_id: str,
    ) -> dict[str, Any]:
        payload = prune_none(
            {
                "tool": tool,
                "params": params,
                "context": context,
                "command_text": command_text,
                "idempotency_key": idempotency_key,
            }
        )
        return self._request(
            "POST",
            "/review/commands/preview",
            payload,
            actor,
            request_id=request_id,
            idempotency_key=idempotency_key,
        )

    def command_execute(
        self,
        tool: str,
        params: dict[str, Any],
        context: dict[str, Any],
        command_text: str | None,
        confirmation_token: str | None,
        idempotency_key: str | None,
        actor: ActorContext,
        request_id: str,
        expected_version: int | None = None,
    ) -> dict[str, Any]:
        payload = prune_none(
            {
                "tool": tool,
                "params": params,
                "context": context,
                "command_text": command_text,
                "confirmation_token": confirmation_token,
                "idempotency_key": idempotency_key,
                "expected_version": expected_version,
            }
        )
        return self._request(
            "POST",
            "/review/commands/execute",
            payload,
            actor,
            request_id=request_id,
            idempotency_key=idempotency_key,
        )

    def get_pack_playback(self, pack_id: str, actor: ActorContext, request_id: str) -> dict[str, Any]:
        return self._request(
            "GET",
            f"/review/packs/{urllib.parse.quote(pack_id)}/playback",
            actor=actor,
            request_id=request_id,
        )

    def export_pack_timecodes(self, pack_id: str, output_format: str, actor: ActorContext, request_id: str) -> Any:
        path = f"/review/packs/{urllib.parse.quote(pack_id)}/export?format={urllib.parse.quote(output_format.lower())}"
        return self._request("GET", path, actor=actor, request_id=request_id)

    def _request(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
        actor: ActorContext | None = None,
        request_id: str | None = None,
        idempotency_key: str | None = None,
    ) -> Any:
        headers = {"Content-Type": "application/json"}
        if request_id:
            headers["X-Request-Id"] = request_id
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        if actor is not None:
            headers.update(actor.headers())
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(
            f"{self.base_url}{path}",
            data=data,
            headers=headers,
            method=method,
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_s) as response:
                raw = response.read().decode("utf-8")
                content_type = response.getheader("Content-Type", "")
                if "application/json" in content_type or raw.startswith("{") or raw.startswith("["):
                    return json.loads(raw) if raw else {}
                return raw
        except urllib.error.HTTPError as exc:
            raise parse_http_error(exc) from exc
        except (urllib.error.URLError, TimeoutError, socket.timeout) as exc:
            raise ReviewApiUnavailable("soccer-review-server is unavailable.") from exc


def parse_http_error(exc: urllib.error.HTTPError) -> ReviewApiError:
    raw = exc.read().decode("utf-8") if exc.fp is not None else ""
    request_id = exc.headers.get("X-Request-Id") if exc.headers else None
    code = "REVIEW_API_ERROR"
    message = exc.reason or "soccer-review-server returned an error."
    details: dict[str, Any] = {}
    if raw:
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            message = raw
        else:
            error = payload.get("error") if isinstance(payload, dict) else None
            if isinstance(error, dict):
                code = str(error.get("code") or code)
                message = str(error.get("message") or message)
                request_id = str(error.get("request_id") or request_id or "")
                details_value = error.get("details")
                details = details_value if isinstance(details_value, dict) else {}
            elif isinstance(payload, dict):
                code = str(payload.get("code") or code)
                message = str(payload.get("message") or message)
                request_id = str(payload.get("request_id") or request_id or "")
    return ReviewApiError(code=code, message=message, request_id=request_id, details=details, status_code=exc.code)


def prune_none(values: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in values.items() if value is not None}
