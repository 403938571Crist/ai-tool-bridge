"""Base policy class for adapting the bridge to domain-specific tools."""

from __future__ import annotations

from .models import Message
from .registry import ToolMeta, get_anthropic_tools, get_openai_tools, get_tool_display, requires_confirmation


class BridgePolicy:
    """Default-safe policy surface used by the state machine."""

    registry: dict[str, ToolMeta] = {}
    final_tools: set[str] = set()
    chain_tools: set[str] = set()

    def get_openai_tools(self, names: list[str] | None = None) -> list[dict]:
        return get_openai_tools(self.registry, names)

    def get_anthropic_tools(self) -> list[dict]:
        return get_anthropic_tools(self.registry)

    def get_tool_display(self, name: str) -> str:
        return get_tool_display(self.registry, name)

    def requires_confirmation(self, name: str) -> bool:
        return requires_confirmation(self.registry, name)

    def build_system_prompt(self, context: dict | None) -> str:
        """Return the system prompt for the current application context."""

        raise NotImplementedError

    def select_tool_names(
        self,
        messages: list[Message],
        context,
        last_tool: str | None,
    ) -> list[str] | None:
        """Optionally narrow the tool list sent to the LLM."""

        return None

    def fallback_tool_name(
        self,
        messages: list[Message],
        context,
    ) -> str | None:
        """Return a fallback tool when the LLM responds with plain text."""

        return None

    def two_phase_nav(
        self,
        messages: list[Message],
        context,
        last_tool: str | None,
    ) -> tuple[str, dict] | None:
        """Optionally emit descriptive text before a link or tool-call event."""

        return None

    def fast_path_text(
        self,
        messages: list[Message],
        context,
        last_tool: str | None,
    ) -> str | None:
        """Optionally bypass the LLM and stream a direct response."""

        return None

    def fast_path_tool_call(
        self,
        messages: list[Message],
        context,
        last_tool: str | None,
    ) -> tuple[str, dict] | None:
        """Optionally bypass the LLM and emit a direct structured tool call."""

        return None

    def allow_text_response(
        self,
        messages: list[Message],
        context,
        last_tool: str | None,
    ) -> bool:
        """Return whether plain text assistant responses are allowed."""

        return True
