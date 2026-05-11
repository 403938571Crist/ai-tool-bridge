"""Tool registry utilities shared by bridge applications."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ToolMeta:
    name: str
    display: str
    description: str
    params_schema: dict = field(default_factory=dict)
    requires_confirmation: bool = True


def get_openai_tools(
    registry: dict[str, ToolMeta],
    names: list[str] | None = None,
) -> list[dict]:
    """Return OpenAI-compatible tool definitions."""

    entries = [registry[name] for name in names if name in registry] if names is not None else registry.values()
    return [
        {
            "type": "function",
            "function": {
                "name": meta.name,
                "description": meta.description,
                "parameters": meta.params_schema
                or {
                    "type": "object",
                    "properties": {},
                    "required": [],
                },
            },
        }
        for meta in entries
    ]


def get_anthropic_tools(registry: dict[str, ToolMeta]) -> list[dict]:
    """Return Anthropic-compatible tool definitions."""

    return [
        {
            "name": meta.name,
            "description": meta.description,
            "input_schema": meta.params_schema
            or {
                "type": "object",
                "properties": {},
                "required": [],
            },
        }
        for meta in registry.values()
    ]


def get_tool_display(registry: dict[str, ToolMeta], name: str) -> str:
    """Return a human-friendly tool display name if available."""

    meta = registry.get(name)
    return meta.display if meta else name


def requires_confirmation(registry: dict[str, ToolMeta], name: str) -> bool:
    """Return whether the tool should require user confirmation."""

    meta = registry.get(name)
    return meta.requires_confirmation if meta else True
