import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
EXAMPLE_DIR = Path(__file__).resolve().parents[1]
for path in (ROOT, EXAMPLE_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from kicad_executor_plugin import launcher_config_path, start_executor_server, stop_executor_server  # noqa: E402
from kicad_tools import KicadExecutorClient  # noqa: E402


def test_executor_endpoints_in_mock_mode(tmp_path):
    board_path = tmp_path / "board.json"
    output_dir = tmp_path / "outputs"
    server = start_executor_server(port=9012)
    time.sleep(0.1)
    assert server is not None

    client = KicadExecutorClient("http://127.0.0.1:9012")
    context = {
      "board_path": str(board_path),
      "output_dir": str(output_dir),
    }

    try:
        listed = client.execute("list_components", context=context)
        assert listed["status"] == "ok"
        assert "R1" in listed["components"]

        moved = client.execute(
            "move_component",
            params={"reference": "R1", "x_mm": 50, "y_mm": 50},
            context=context,
        )
        assert moved["status"] == "ok"

        routed = client.execute("auto_route", params={"net_name": "Net-R1-R2"}, context=context)
        assert routed["status"] == "ok"

        drc = client.execute("run_drc", context=context)
        assert drc["status"] == "ok"

        exported = client.execute("export_gerber", params={"output_dir": str(output_dir)}, context=context)
        assert exported["status"] == "ok"
        assert (output_dir / "demo-board-F_Cu.gbr").exists()
    finally:
        stop_executor_server()


def test_launcher_config_path_follows_installed_plugin_directory(tmp_path, monkeypatch):
    plugin_file = tmp_path / "KiCad" / "10.0" / "scripting" / "plugins" / "kicad_executor_plugin.py"
    plugin_file.parent.mkdir(parents=True)
    plugin_file.write_text("# installed plugin", encoding="utf-8")
    monkeypatch.setattr("kicad_executor_plugin.__file__", str(plugin_file))

    assert launcher_config_path() == plugin_file.with_name("ai_tool_bridge_launcher.json")
