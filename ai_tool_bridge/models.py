"""Shared request and event models for bridge applications."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ToolCallMsg(BaseModel):
    id: str
    name: str
    display: str = ""
    params: dict = Field(default_factory=dict)


class ToolResultMsg(BaseModel):
    id: str
    name: str
    status: str
    result: str = ""
    refresh_hint: dict | None = None


class Message(BaseModel):
    role: str
    content: str = ""
    tool_call: ToolCallMsg | None = None
    tool_result: ToolResultMsg | None = None


class ChatRequest(BaseModel):
    messages: list[Message]
    context: dict | None = None
