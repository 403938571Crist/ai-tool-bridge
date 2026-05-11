"""Policy implementation for the KiCad AI Copilot demo."""

from __future__ import annotations

from ai_tool_bridge.engine import last_user_text, normalize_text
from ai_tool_bridge.policy import BridgePolicy

from kicad_tools import KICAD_TOOLS


class KicadPolicy(BridgePolicy):
    registry = KICAD_TOOLS
    final_tools = {"run_drc", "export_gerber"}
    chain_tools = {"move_component", "auto_route"}

    def build_system_prompt(self, context: dict | None) -> str:
        context = context or {}
        board_name = context.get("board_name", "unknown-board.kicad_pcb")
        output_dir = context.get("output_dir", "outputs")
        tool_list = ", ".join(self.registry.keys())
        return (
            "You are a KiCad AI copilot for PCB editing tasks.\n"
            f"Current board: {board_name}\n"
            f"Default artifact directory: {output_dir}\n"
            f"Available tools: {tool_list}\n"
            "Rules:\n"
            "- Use list_components for inventory requests.\n"
            "- Use move_component only when the user clearly requests moving a component.\n"
            "- Use auto_route only when the user asks to route a named net.\n"
            "- Use run_drc to inspect design-rule issues.\n"
            "- Use export_gerber for manufacturing export requests.\n"
            "- Keep answers concise and operational.\n"
        )

    def fallback_tool_name(self, messages, context) -> str | None:
        text = normalize_text(last_user_text(messages))
        if any(keyword in text for keyword in ("列出元器件", "所有元器件", "listcomponents", "components", "bom")):
            return "list_components"
        if "rundrc" in text or "运行drc" in text or "drc" == text:
            return "run_drc"
        if "导出gerber" in text or "exportgerber" in text or "gerber" in text:
            return "export_gerber"
        return None
