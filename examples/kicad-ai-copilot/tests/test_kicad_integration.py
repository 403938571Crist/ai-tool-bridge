import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
EXAMPLE_DIR = Path(__file__).resolve().parents[1]
for path in (ROOT, EXAMPLE_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from kicad_executor_plugin import execute_tool, pcbnew  # noqa: E402


def test_mock_board_move_component_round_trip(tmp_path):
    board_path = tmp_path / "board.json"
    context = {"board_path": str(board_path)}

    execute_tool("list_components", context=context)
    result = execute_tool(
        "move_component",
        params={"reference": "R1", "x_mm": 50, "y_mm": 50},
        context=context,
    )

    board = json.loads(board_path.read_text(encoding="utf-8"))
    assert result["status"] == "ok"
    assert board["components"]["R1"]["x_mm"] == 50.0
    assert board["components"]["R1"]["y_mm"] == 50.0


@pytest.mark.skipif(pcbnew is None, reason="KiCad pcbnew module is not available")
def test_live_kicad_runtime_is_available():
    assert pcbnew is not None
