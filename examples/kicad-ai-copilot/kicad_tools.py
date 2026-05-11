"""KiCad tool registry and executor client helpers."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from ai_tool_bridge.registry import ToolMeta


KICAD_TOOLS = {
    "list_components": ToolMeta(
        name="list_components",
        display="List Components",
        description="List all component references that exist on the currently opened PCB.",
        requires_confirmation=False,
    ),
    "move_component": ToolMeta(
        name="move_component",
        display="Move Component",
        description="Move a component reference to a new X/Y coordinate in millimeters. Ask for confirmation before execution.",
        params_schema={
            "type": "object",
            "properties": {
                "reference": {"type": "string"},
                "x_mm": {"type": "number"},
                "y_mm": {"type": "number"},
            },
            "required": ["reference", "x_mm", "y_mm"],
        },
        requires_confirmation=True,
    ),
    "run_drc": ToolMeta(
        name="run_drc",
        display="Run DRC",
        description="Run a design-rule check for the current PCB and return a concise summary of violations.",
        requires_confirmation=False,
    ),
    "auto_route": ToolMeta(
        name="auto_route",
        display="Auto Route Net",
        description="Create a simple route for a named net using the executor plugin. Ask for confirmation before execution.",
        params_schema={
            "type": "object",
            "properties": {
                "net_name": {"type": "string"},
            },
            "required": ["net_name"],
        },
        requires_confirmation=True,
    ),
    "export_gerber": ToolMeta(
        name="export_gerber",
        display="Export Gerber",
        description="Export Gerber and BOM artifacts for the current PCB into the requested output directory.",
        params_schema={
            "type": "object",
            "properties": {
                "output_dir": {"type": "string"},
            },
            "required": ["output_dir"],
        },
        requires_confirmation=False,
    ),
}


class KicadExecutorClient:
    """HTTP client for the KiCad executor plugin."""

    def __init__(self, base_url: str = "http://127.0.0.1:9002") -> None:
        self.base_url = base_url.rstrip("/")

    def execute(self, tool: str, params: dict[str, Any] | None = None, context: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = json.dumps(
            {
                "tool": tool,
                "params": params or {},
                "context": context or {},
            }
        ).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url}/execute",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Executor returned HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(
                f"Unable to reach the KiCad executor at {self.base_url}. Start the plugin in KiCad first."
            ) from exc

    def health(self) -> dict[str, Any]:
        request = urllib.request.Request(f"{self.base_url}/health", method="GET")
        with urllib.request.urlopen(request, timeout=5) as response:
            return json.loads(response.read().decode("utf-8"))


def build_demo_context(
    board_path: Path,
    executor_url: str = "http://127.0.0.1:9002",
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Build the bridge context used by the KiCad demo."""

    return {
        "board_path": str(board_path),
        "board_name": board_path.name,
        "executor_url": executor_url,
        "output_dir": str(output_dir or board_path.parent / "outputs"),
        "use_live_board": board_path.suffix.lower() == ".kicad_pcb",
    }
