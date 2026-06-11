"""Public package exports for the reusable soccer command bridge core."""

from .config import load_config
from .engine import chat_stream, last_tool_result_name, last_user_text, normalize_text, to_api_messages
from .logging_util import setup_logging
from .models import ChatRequest, Message, ToolCallMsg, ToolResultMsg
from .policy import BridgePolicy
from .providers import llm_call, make_client
from .registry import ToolMeta, get_anthropic_tools, get_openai_tools, get_tool_display, requires_confirmation
from .server import create_app, run
from .sse import sse, stream_tokens

__all__ = [
    "load_config",
    "setup_logging",
    "ChatRequest",
    "Message",
    "ToolCallMsg",
    "ToolResultMsg",
    "sse",
    "stream_tokens",
    "ToolMeta",
    "get_openai_tools",
    "get_anthropic_tools",
    "get_tool_display",
    "requires_confirmation",
    "make_client",
    "llm_call",
    "BridgePolicy",
    "chat_stream",
    "to_api_messages",
    "last_tool_result_name",
    "last_user_text",
    "normalize_text",
    "create_app",
    "run",
]
