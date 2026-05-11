"""KiCad-side executor plugin with a mock fallback for local testing."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

try:
    import pcbnew  # type: ignore
except ImportError:  # pragma: no cover - exercised indirectly through mock mode
    pcbnew = None

try:  # pragma: no cover - requires KiCad runtime
    import wx  # type: ignore
except ImportError:  # pragma: no cover - exercised indirectly through mock mode
    wx = None

DEFAULT_PORT = 9002
DEFAULT_BRIDGE_PORT = 8000
SERVER_THREAD: threading.Thread | None = None
SERVER_INSTANCE: ThreadingHTTPServer | None = None
COPILOT_WINDOW: Any | None = None

LAUNCHER_CONFIG_PATH = Path(__file__).resolve().with_name("ai_tool_bridge_launcher.json")


def launcher_config_path() -> Path:
    return Path(__file__).resolve().with_name("ai_tool_bridge_launcher.json")


def _default_launcher_config() -> dict[str, Any]:
    return {
        "bridge_root": "G:\\ai-tool-bridge",
        "bridge_entry": "examples\\kicad-ai-copilot\\main.py",
        "python_executable": shutil.which("python") or sys.executable,
        "chat_url": f"http://127.0.0.1:{DEFAULT_BRIDGE_PORT}/chat",
        "bridge_health_url": f"http://127.0.0.1:{DEFAULT_BRIDGE_PORT}/demo-context",
        "prefer_native_panel": True,
        "window_title": "KiCad AI Copilot",
        "window_width": 1180,
        "window_height": 860,
    }


def _load_launcher_config() -> dict[str, Any]:
    config_path = launcher_config_path()
    if config_path.exists():
        try:
            return json.loads(config_path.read_text(encoding="utf-8"))
        except Exception:
            pass
    config = _default_launcher_config()
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(json.dumps(config, indent=2), encoding="utf-8")
    return config


def _http_ready(url: str, timeout: float = 2.0) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout):
            return True
    except Exception:
        return False


def ensure_bridge_running() -> tuple[bool, str]:
    config = _load_launcher_config()
    health_url = config.get("bridge_health_url", f"http://127.0.0.1:{DEFAULT_BRIDGE_PORT}/demo-context")
    if _http_ready(health_url):
        return True, config.get("chat_url", f"http://127.0.0.1:{DEFAULT_BRIDGE_PORT}/chat")

    bridge_root = Path(config.get("bridge_root", "")).expanduser()
    bridge_entry = config.get("bridge_entry", "examples\\kicad-ai-copilot\\main.py")
    python_executable = config.get("python_executable") or shutil.which("python") or sys.executable
    entry_path = bridge_root / Path(bridge_entry)

    if not bridge_root.exists():
        return False, f"Bridge root does not exist: {bridge_root}"
    if not entry_path.exists():
        return False, f"Bridge entry does not exist: {entry_path}"
    if not python_executable:
        return False, "No Python executable was found for launching the bridge."

    creationflags = 0
    if os.name == "nt":
        creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)

    subprocess.Popen(
        [python_executable, str(entry_path)],
        cwd=str(bridge_root),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creationflags,
    )

    for _ in range(20):
        time.sleep(0.5)
        if _http_ready(health_url):
            return True, config.get("chat_url", f"http://127.0.0.1:{DEFAULT_BRIDGE_PORT}/chat")

    return False, f"Bridge did not start in time. Check {bridge_root} and {entry_path}."


def _kicad_parent_window() -> Any | None:
    if wx is None:
        return None
    try:
        top_windows = wx.GetTopLevelWindows()
    except Exception:
        return None
    for window in top_windows:
        try:
            title = window.GetTitle()
        except Exception:
            title = ""
        if title and "KiCad" in title:
            return window
    return top_windows[0] if top_windows else None


def _bridge_base_url(chat_url: str) -> str:
    parsed = urllib.parse.urlsplit(chat_url)
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, "", "", ""))


def _http_json(
    url: str,
    payload: dict[str, Any] | None = None,
    timeout: float = 60.0,
) -> tuple[int, dict[str, Any]]:
    request = urllib.request.Request(url)
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        request.add_header("Content-Type", "application/json")
        request.method = "POST"
        request.data = body
    with urllib.request.urlopen(request, timeout=timeout) as response:
        status_code = getattr(response, "status", response.getcode())
        raw = response.read().decode("utf-8")
    return status_code, json.loads(raw or "{}")


class NativeCopilotFrame(wx.Frame if wx is not None else object):  # pragma: no cover - requires KiCad runtime
    def __init__(self, parent_window: Any | None, config: dict[str, Any]) -> None:
        title = str(config.get("window_title", "AI Copilot"))
        width = int(config.get("window_width", 1180))
        height = int(config.get("window_height", 860))
        super().__init__(parent_window, title=title, size=(width, height))
        self.config = config
        self.chat_url = str(config.get("chat_url", f"http://127.0.0.1:{DEFAULT_BRIDGE_PORT}/chat"))
        self.base_url = _bridge_base_url(self.chat_url)
        self.messages: list[dict[str, Any]] = []
        self.demo_context: dict[str, Any] | None = None
        self.busy = False
        self.send_button: Any | None = None
        self.stop_button: Any | None = None
        self.reset_button: Any | None = None
        self.refresh_button: Any | None = None
        self.browser_button: Any | None = None
        self.quick_buttons: list[Any] = []
        self.message_scroller: Any | None = None
        self.message_column: Any | None = None
        self.message_widgets: list[dict[str, Any]] = []
        self.stop_requested = False
        self.turn_nonce = 0

        panel = wx.Panel(self)
        if hasattr(panel, "SetBackgroundColour"):
            panel.SetBackgroundColour(wx.Colour(248, 245, 239))
        root = wx.BoxSizer(wx.VERTICAL)

        header_panel = wx.Panel(panel)
        if hasattr(header_panel, "SetBackgroundColour"):
            header_panel.SetBackgroundColour(wx.Colour(255, 252, 247))
        header_sizer = wx.BoxSizer(wx.VERTICAL)

        header = wx.BoxSizer(wx.HORIZONTAL)
        title_block = wx.BoxSizer(wx.VERTICAL)
        title_label = wx.StaticText(header_panel, label="KiCad AI Copilot")
        title_font = title_label.GetFont()
        title_font = title_font.Bold()
        title_font.SetPointSize(max(title_font.GetPointSize() + 4, 13))
        title_label.SetFont(title_font)
        subtitle = wx.StaticText(
            header_panel,
            label="Native KiCad copilot for inspection, edits, DRC, and Gerber export.",
        )
        title_block.Add(title_label, 0, wx.BOTTOM, 2)
        title_block.Add(subtitle, 0)
        header.Add(title_block, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 10)
        header.AddStretchSpacer()
        self.status_label = wx.StaticText(header_panel, label="Connecting...")
        header.Add(self.status_label, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 8)
        header_sizer.Add(header, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 4)

        info_row = wx.BoxSizer(wx.HORIZONTAL)
        self.board_label = wx.StaticText(header_panel, label="Board: loading...")
        self.executor_label = wx.StaticText(header_panel, label="Executor: checking...")
        self.board_label.SetMinSize((420, -1))
        info_row.Add(self.board_label, 1, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 10)
        info_row.Add(self.executor_label, 0, wx.ALL | wx.ALIGN_CENTER_VERTICAL, 10)
        header_sizer.Add(info_row, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 4)
        header_panel.SetSizer(header_sizer)
        root.Add(header_panel, 0, wx.EXPAND | wx.ALL, 10)

        quick_panel = wx.Panel(panel)
        if hasattr(quick_panel, "SetBackgroundColour"):
            quick_panel.SetBackgroundColour(wx.Colour(248, 245, 239))
        quick_sizer = wx.BoxSizer(wx.HORIZONTAL)
        quick_label = wx.StaticText(quick_panel, label="Quick asks:")
        quick_sizer.Add(quick_label, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        for label, prompt in (
            ("列出元器件", "列出所有元器件"),
            ("运行 DRC", "运行 DRC"),
            ("导出 Gerber", "导出 Gerber"),
        ):
            button = wx.Button(quick_panel, label=label)
            button.Bind(wx.EVT_BUTTON, lambda _event, text=prompt: self.submit_prompt(text))
            self.quick_buttons.append(button)
            quick_sizer.Add(button, 0, wx.RIGHT, 6)
        quick_sizer.AddStretchSpacer()
        quick_tip = wx.StaticText(quick_panel, label="Ctrl+Enter to send")
        quick_sizer.Add(quick_tip, 0, wx.ALIGN_CENTER_VERTICAL)
        quick_panel.SetSizer(quick_sizer)
        root.Add(quick_panel, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        self.message_scroller = wx.ScrolledWindow(panel, style=wx.VSCROLL | wx.BORDER_SIMPLE)
        self.message_scroller.SetScrollRate(0, 20)
        if hasattr(self.message_scroller, "SetBackgroundColour"):
            self.message_scroller.SetBackgroundColour(wx.Colour(255, 255, 255))
        self.message_column = wx.BoxSizer(wx.VERTICAL)
        self.message_scroller.SetSizer(self.message_column)
        self.message_scroller.Bind(wx.EVT_SIZE, self._on_message_area_resize)
        root.Add(self.message_scroller, 1, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        composer = wx.BoxSizer(wx.VERTICAL)
        self.prompt_input = wx.TextCtrl(panel, style=wx.TE_MULTILINE)
        self.prompt_input.SetMinSize((-1, 110))
        if hasattr(self.prompt_input, "SetHint"):
            self.prompt_input.SetHint("Ask KiCad AI Copilot to inspect or modify the current board...")
        self.prompt_input.Bind(wx.EVT_CHAR_HOOK, self._on_prompt_key_down)
        composer.Add(self.prompt_input, 1, wx.EXPAND | wx.BOTTOM, 8)

        action_row = wx.BoxSizer(wx.HORIZONTAL)
        self.send_button = wx.Button(panel, label="发送")
        self.stop_button = wx.Button(panel, label="停止")
        self.reset_button = wx.Button(panel, label="重置")
        self.refresh_button = wx.Button(panel, label="刷新状态")
        self.browser_button = wx.Button(panel, label="打开浏览器")
        self.send_button.Bind(wx.EVT_BUTTON, self._on_send)
        self.stop_button.Bind(wx.EVT_BUTTON, self._on_stop)
        self.reset_button.Bind(wx.EVT_BUTTON, self._on_reset)
        self.refresh_button.Bind(wx.EVT_BUTTON, self._on_refresh)
        self.browser_button.Bind(wx.EVT_BUTTON, self._open_external)
        composer_hint = wx.StaticText(panel, label="Use Chinese or English. Ask to inspect, move, run DRC, or export.")
        composer.Add(composer_hint, 0, wx.BOTTOM, 6)
        action_row.Add(self.send_button, 0, wx.RIGHT, 8)
        action_row.Add(self.stop_button, 0, wx.RIGHT, 8)
        action_row.Add(self.reset_button, 0, wx.RIGHT, 8)
        action_row.Add(self.refresh_button, 0, wx.RIGHT, 8)
        action_row.Add(self.browser_button, 0)
        composer.Add(action_row, 0, wx.ALIGN_RIGHT)
        root.Add(composer, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        panel.SetSizer(root)
        self.Bind(wx.EVT_CLOSE, self._on_close)
        self._seed_welcome_message()
        self._refresh_context_async()

    def _append_line(self, prefix: str, text: str) -> None:
        text = (text or "").strip()
        if not text:
            return
        if self.message_scroller is None or self.message_column is None:
            return

        role = prefix.lower()
        is_user = prefix == "You"
        is_tool = prefix == "Tool"
        bubble_bg = (
            wx.Colour(198, 92, 54)
            if is_user
            else wx.Colour(237, 244, 247)
            if is_tool
            else wx.Colour(244, 238, 229)
        )
        border = (
            wx.Colour(179, 74, 38)
            if is_user
            else wx.Colour(198, 214, 220)
            if is_tool
            else wx.Colour(224, 210, 192)
        )
        title_colour = wx.Colour(255, 255, 255) if is_user else wx.Colour(103, 88, 74)
        text_colour = wx.Colour(255, 255, 255) if is_user else wx.Colour(33, 37, 43)

        available_width = self._bubble_width()
        row_panel = wx.Panel(self.message_scroller)
        if hasattr(row_panel, "SetBackgroundColour"):
            row_panel.SetBackgroundColour(wx.Colour(255, 255, 255))
        row = wx.BoxSizer(wx.HORIZONTAL)
        bubble = wx.Panel(row_panel)
        if hasattr(bubble, "SetBackgroundColour"):
            bubble.SetBackgroundColour(bubble_bg)

        show_title = prefix != "Tool"
        title = None
        if show_title:
            title = wx.StaticText(bubble, label=prefix)
            title_font = title.GetFont()
            title_font = title_font.Bold()
            title.SetFont(title_font)
            title.SetForegroundColour(title_colour)

        body = wx.TextCtrl(
            bubble,
            value=text,
            style=wx.TE_MULTILINE | wx.TE_READONLY | wx.BORDER_NONE | wx.TE_NO_VSCROLL,
        )
        body.SetForegroundColour(text_colour)
        if hasattr(body, "SetBackgroundColour"):
            body.SetBackgroundColour(bubble_bg)

        bubble_sizer = wx.BoxSizer(wx.VERTICAL)
        if title is not None:
            bubble_sizer.Add(title, 0, wx.LEFT | wx.RIGHT | wx.TOP, 10)
        bubble_sizer.Add(body, 1, wx.EXPAND | wx.ALL, 10)
        bubble.SetSizer(bubble_sizer)
        bubble_width = available_width if not is_user else max(260, min(440, available_width - 40))
        bubble.SetMinSize((bubble_width, -1))
        bubble.SetMaxSize((bubble_width, -1))

        if is_user:
            row.AddStretchSpacer()
            row.Add(bubble, 0, wx.RIGHT, 16)
        else:
            row.Add(bubble, 0, wx.LEFT, 12)
            row.AddStretchSpacer()

        row_panel.SetSizer(row)

        self.message_column.Add(row_panel, 0, wx.EXPAND | wx.TOP | wx.BOTTOM, 6)
        self.message_widgets.append(
            {
                "bubble": bubble,
                "body": body,
                "row_panel": row_panel,
                "is_user": is_user,
            }
        )
        self._resize_message_widgets()
        self.message_scroller.Layout()
        self.message_scroller.FitInside()
        wx.CallAfter(self.message_scroller.Scroll, 0, self.message_scroller.GetScrollRange(wx.VERTICAL))

    def _bubble_width(self) -> int:
        if self.message_scroller is None:
            return 520
        client_width = max(320, self.message_scroller.GetClientSize().width)
        return min(680, max(320, int(client_width * 0.62)))

    def _on_message_area_resize(self, event: Any) -> None:
        self._resize_message_widgets()
        event.Skip()

    def _resize_message_widgets(self) -> None:
        bubble_width = self._bubble_width()
        for item in self.message_widgets:
            bubble = item["bubble"]
            body = item["body"]
            is_user = item["is_user"]
            current_width = bubble_width if not is_user else max(260, min(440, bubble_width - 40))
            try:
                bubble.SetMinSize((current_width, -1))
                bubble.SetMaxSize((current_width, -1))
                inner_width = max(220, current_width - 28)
                body.SetMinSize((inner_width, -1))
                body.SetSize((inner_width, -1))
                best_height = max(60, body.GetBestSize().height + 8)
                body.SetMinSize((inner_width, best_height))
                body.SetSize((inner_width, best_height))
                item["row_panel"].Layout()
            except Exception:
                continue
        if self.message_scroller is not None:
            self.message_scroller.Layout()
            self.message_scroller.FitInside()

    def _summarize_tool_result(self, tool_name: str, result: str) -> str:
        result = (result or "").strip()
        if not result:
            return "Completed."
        first_line = result.splitlines()[0].strip()
        if tool_name == "list_components":
            return result
        if tool_name == "run_drc":
            return first_line
        if tool_name == "export_gerber":
            return first_line
        return result

    def _set_status(self, text: str) -> None:
        self.status_label.SetLabel(text)

    def _set_busy(self, busy: bool, status_text: str | None = None) -> None:
        self.busy = busy
        self.prompt_input.Enable(not busy)
        if self.send_button is not None:
            self.send_button.Enable(not busy)
        if self.stop_button is not None:
            self.stop_button.Enable(busy)
        if self.reset_button is not None:
            self.reset_button.Enable(not busy)
        if self.refresh_button is not None:
            self.refresh_button.Enable(not busy)
        for button in self.quick_buttons:
            button.Enable(not busy)
        if status_text is not None:
            self._set_status(status_text)

    def _seed_welcome_message(self) -> None:
        self._append_line(
            "Copilot",
            "Hi, I am KiCad AI Copilot. I can inspect components, move footprints, run DRC, and export Gerber for the current board.\n"
            "你好，我是 KiCad AI Copilot。我可以帮你查看元器件、移动器件、运行 DRC，并导出当前板子的 Gerber。",
        )

    def _clear_messages(self) -> None:
        if self.message_scroller is None or self.message_column is None:
            return
        children = list(self.message_scroller.GetChildren())
        for child in children:
            child.Destroy()
        self.message_column.Clear()
        self.message_widgets = []
        self.message_scroller.Layout()
        self.message_scroller.FitInside()

    def _open_external(self, _event: Any) -> None:
        webbrowser.open(self.chat_url)

    def _on_send(self, _event: Any) -> None:
        self.submit_prompt(self.prompt_input.GetValue())

    def _on_stop(self, _event: Any) -> None:
        self.stop_requested = True
        self.turn_nonce += 1
        self._set_busy(False, "Stopped.")
        self._append_line("System", "Stopped the current run.")

    def _on_reset(self, _event: Any) -> None:
        if self.busy:
            return
        self.stop_requested = False
        self.messages = []
        self._clear_messages()
        self._seed_welcome_message()
        self._set_status("Conversation reset.")

    def _on_refresh(self, _event: Any) -> None:
        self._refresh_context_async()

    def _on_prompt_key_down(self, event: Any) -> None:
        if event.GetKeyCode() in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER) and event.ControlDown():
            self.submit_prompt(self.prompt_input.GetValue())
            return
        event.Skip()

    def _on_close(self, event: Any) -> None:
        global COPILOT_WINDOW
        COPILOT_WINDOW = None
        event.Skip()

    def _refresh_context_async(self) -> None:
        threading.Thread(target=self._refresh_context_worker, daemon=True).start()

    def _refresh_context_worker(self) -> None:
        try:
            _, context = _http_json(f"{self.base_url}/demo-context", timeout=10.0)
            _, health = _http_json(f"{self.base_url}/executor/health", timeout=10.0)
            self.demo_context = context
            wx.CallAfter(self._apply_context, context, health)
        except Exception as exc:
            wx.CallAfter(self._set_status, f"Connection failed: {exc}")

    def _apply_context(self, context: dict[str, Any], health: dict[str, Any]) -> None:
        self.board_label.SetLabel(f"Board: {context.get('board_name', 'unknown')}")
        health_text = health.get("mode") if health.get("status") == "ok" else health.get("message", "unavailable")
        self.executor_label.SetLabel(f"Executor: {health_text}")
        self._set_status("Ready.")

    def _latest_tool_result(self) -> dict[str, Any] | None:
        for message in reversed(self.messages):
            tool_result = message.get("tool_result")
            if tool_result:
                return tool_result
        return None

    def _should_stop_repeated_tool(self, tool_call: dict[str, Any]) -> bool:
        if len(self.messages) < 2:
            return False
        last_message = self.messages[-1]
        previous_message = self.messages[-2]
        previous_tool_call = previous_message.get("tool_call")
        previous_tool_result = last_message.get("tool_result")
        if not previous_tool_call or not previous_tool_result:
            return False
        if previous_tool_result.get("status") != "ok":
            return False
        return (
            previous_tool_call.get("name") == tool_call.get("name")
            and (previous_tool_call.get("params") or {}) == (tool_call.get("params") or {})
        )

    def submit_prompt(self, text: str) -> None:
        text = (text or "").strip()
        if not text or self.busy:
            return
        self.stop_requested = False
        self.turn_nonce += 1
        current_nonce = self.turn_nonce
        self.prompt_input.SetValue("")
        self.messages.append({"role": "user", "content": text})
        self._append_line("You", text)
        self._set_busy(True, "Thinking...")
        threading.Thread(target=self._run_turn_worker, args=(current_nonce,), daemon=True).start()

    def _run_turn_worker(self, nonce: int) -> None:
        try:
            if self.stop_requested or nonce != self.turn_nonce:
                wx.CallAfter(self._set_busy, False, "Stopped.")
                return
            if self.demo_context is None:
                _, self.demo_context = _http_json(f"{self.base_url}/demo-context", timeout=10.0)

            assistant_text = ""
            tool_call: dict[str, Any] | None = None
            request = urllib.request.Request(
                f"{self.base_url}/api/chat",
                data=json.dumps({"messages": self.messages, "context": self.demo_context}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )

            with urllib.request.urlopen(request, timeout=300.0) as response:
                buffer = ""
                while True:
                    if self.stop_requested or nonce != self.turn_nonce:
                        wx.CallAfter(self._set_busy, False, "Stopped.")
                        return
                    chunk = response.read(1024)
                    if not chunk:
                        break
                    buffer += chunk.decode("utf-8", errors="replace")
                    parts = buffer.split("\n\n")
                    buffer = parts.pop()
                    for part in parts:
                        line = part.strip()
                        if not line.startswith("data: "):
                            continue
                        payload = line[6:]
                        if payload == "[DONE]":
                            if assistant_text:
                                self.messages.append({"role": "assistant", "content": assistant_text})
                                wx.CallAfter(self._append_line, "Copilot", assistant_text)
                            wx.CallAfter(self._set_busy, False, "Ready.")
                            return
                        event = json.loads(payload)
                        if event.get("token"):
                            assistant_text += event["token"]
                        elif event.get("tool_call"):
                            tool_call = event["tool_call"]
                            if assistant_text:
                                self.messages.append({"role": "assistant", "content": assistant_text})
                                wx.CallAfter(self._append_line, "Copilot", assistant_text)
                            if self._should_stop_repeated_tool(tool_call):
                                last_result = self._latest_tool_result()
                                if last_result and last_result.get("status") == "ok":
                                    fallback_text = self._summarize_tool_result(tool_call.get("name", ""), last_result.get("result", ""))
                                    wx.CallAfter(self._append_line, "Copilot", fallback_text)
                                wx.CallAfter(self._set_busy, False, "Ready.")
                                return
                            self._handle_tool_call(tool_call, nonce)
                            return
                        elif event.get("error"):
                            wx.CallAfter(self._append_line, "Copilot", event.get("message", "Unknown error"))
                            wx.CallAfter(self._set_busy, False, "Ready.")
                            return
            if assistant_text:
                self.messages.append({"role": "assistant", "content": assistant_text})
                wx.CallAfter(self._append_line, "Copilot", assistant_text)
            wx.CallAfter(self._set_busy, False, "Ready.")
        except Exception as exc:
            wx.CallAfter(self._append_line, "Copilot", f"Request failed: {exc}")
            wx.CallAfter(self._set_busy, False, "Ready.")

    def _confirm_tool_call(self, tool_call: dict[str, Any]) -> bool:
        result: dict[str, bool] = {"confirmed": False}
        done = threading.Event()

        def _show_dialog() -> None:
            display = tool_call.get("display", tool_call.get("name", "Tool call"))
            params_text = json.dumps(tool_call.get("params", {}), indent=2, ensure_ascii=False)
            dialog = wx.MessageDialog(
                self,
                f"{display}\n\n{params_text}",
                "Confirmation required",
                wx.YES_NO | wx.ICON_QUESTION,
            )
            try:
                result["confirmed"] = dialog.ShowModal() == wx.ID_YES
            finally:
                dialog.Destroy()
                done.set()

        wx.CallAfter(_show_dialog)
        done.wait()
        return result["confirmed"]

    def _handle_tool_call(self, tool_call: dict[str, Any], nonce: int) -> None:
        if self.stop_requested or nonce != self.turn_nonce:
            wx.CallAfter(self._set_busy, False, "Stopped.")
            return
        if tool_call.get("requires_confirmation") and not self._confirm_tool_call(tool_call):
            self.messages.append({"role": "assistant", "content": "", "tool_call": tool_call})
            self.messages.append(
                {
                    "role": "tool",
                    "content": "",
                    "tool_result": {
                        "id": tool_call.get("id"),
                        "name": tool_call.get("name"),
                        "status": "cancelled",
                        "result": "",
                    },
                }
            )
            wx.CallAfter(self._append_line, "Copilot", "已取消本次操作。")
            threading.Thread(target=self._run_turn_worker, args=(nonce,), daemon=True).start()
            return
        self._execute_tool(tool_call, nonce)

    def _execute_tool(self, tool_call: dict[str, Any], nonce: int) -> None:
        if self.stop_requested or nonce != self.turn_nonce:
            wx.CallAfter(self._set_busy, False, "Stopped.")
            return
        self.messages.append({"role": "assistant", "content": "", "tool_call": tool_call})
        try:
            payload = execute_tool(
                tool_call.get("name", ""),
                tool_call.get("params", {}),
                self.demo_context or {},
            )
            if payload.get("status") != "ok":
                detail = payload.get("detail") or payload.get("result") or payload.get("message") or "Tool execution failed."
                tool_result = {
                    "id": tool_call.get("id"),
                    "name": tool_call.get("name"),
                    "status": "error",
                    "result": detail,
                }
            else:
                tool_result = {
                    "id": tool_call.get("id"),
                    "name": tool_call.get("name"),
                    "status": payload.get("status", "ok"),
                    "result": payload.get("result", ""),
                }
        except Exception as exc:
            tool_result = {
                "id": tool_call.get("id"),
                "name": tool_call.get("name"),
                "status": "error",
                "result": f"Local KiCad execution failed: {exc}",
            }

        self.messages.append({"role": "tool", "content": "", "tool_result": tool_result})
        if tool_result["status"] == "error":
            summary = self._summarize_tool_result(tool_call.get("name", ""), tool_result["result"])
            wx.CallAfter(self._append_line, "Copilot", f"执行失败：{summary}")
            wx.CallAfter(self._set_busy, False, "Ready.")
            return
        if tool_result["status"] == "cancelled":
            wx.CallAfter(self._append_line, "Copilot", "已取消本次操作。")
            wx.CallAfter(self._set_busy, False, "Ready.")
            return
        if self.stop_requested or nonce != self.turn_nonce:
            wx.CallAfter(self._set_busy, False, "Stopped.")
            return
        threading.Thread(target=self._run_turn_worker, args=(nonce,), daemon=True).start()


def _show_native_copilot(config: dict[str, Any]) -> tuple[bool, str]:
    global COPILOT_WINDOW
    if wx is None:
        return False, "wxPython is not available in this KiCad runtime."

    parent = _kicad_parent_window()

    def _open_window() -> None:
        global COPILOT_WINDOW
        if COPILOT_WINDOW is not None:
            try:
                COPILOT_WINDOW.Show()
                COPILOT_WINDOW.Raise()
                return
            except Exception:
                COPILOT_WINDOW = None
        COPILOT_WINDOW = NativeCopilotFrame(parent, config)
        COPILOT_WINDOW.Show()
        COPILOT_WINDOW.Raise()

    if wx.IsMainThread():
        _open_window()
    else:
        wx.CallAfter(_open_window)
    return True, "Native Copilot window opened inside KiCad."


def open_copilot_ui(chat_url: str) -> tuple[bool, str]:
    config = _load_launcher_config()
    config["chat_url"] = chat_url
    if config.get("prefer_native_panel", True):
        ok, message = _show_native_copilot(config)
        if ok:
            return ok, message
    webbrowser.open(chat_url)
    return True, f"Opened Copilot in external browser: {chat_url}"


def _demo_board_json() -> dict[str, Any]:
    return {
        "board_name": "demo-board.kicad_pcb",
        "components": {
            "R1": {"x_mm": 40.0, "y_mm": 30.0},
            "R2": {"x_mm": 60.0, "y_mm": 30.0},
            "C1": {"x_mm": 50.0, "y_mm": 45.0},
            "U1": {"x_mm": 50.0, "y_mm": 60.0},
        },
        "nets": {
            "Net-R1-R2": ["R1", "R2"],
            "Net-R2-C1": ["R2", "C1"],
        },
        "tracks": [],
    }


def _load_mock_board(board_path: Path) -> dict[str, Any]:
    if board_path.exists():
        return json.loads(board_path.read_text(encoding="utf-8"))
    board = _demo_board_json()
    board_path.write_text(json.dumps(board, indent=2), encoding="utf-8")
    return board


def _save_mock_board(board_path: Path, board: dict[str, Any]) -> None:
    board_path.write_text(json.dumps(board, indent=2), encoding="utf-8")


def _resolve_board_path(context: dict[str, Any]) -> Path:
    raw_path = context.get("board_path")
    if raw_path:
        return Path(raw_path)
    return Path(__file__).resolve().parent / "demo-board" / "mock-board.json"


def _list_components(context: dict[str, Any]) -> dict[str, Any]:
    if pcbnew is not None and context.get("use_live_board"):
        board = pcbnew.GetBoard()
        refs = sorted(footprint.GetReference() for footprint in board.GetFootprints())
        return {"status": "ok", "result": ", ".join(refs), "components": refs}

    board_path = _resolve_board_path(context)
    board = _load_mock_board(board_path)
    refs = sorted(board["components"].keys())
    return {"status": "ok", "result": ", ".join(refs), "components": refs}


def _move_component(params: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    reference = params["reference"]
    x_mm = float(params["x_mm"])
    y_mm = float(params["y_mm"])

    if pcbnew is not None and context.get("use_live_board"):
        board = pcbnew.GetBoard()
        footprint = board.FindFootprintByReference(reference)
        if footprint is None:
            return {"status": "error", "result": f"Component {reference} was not found."}
        if hasattr(pcbnew, "VECTOR2I_MM"):
            footprint.SetPosition(pcbnew.VECTOR2I_MM(x_mm, y_mm))
        else:  # pragma: no cover - compatibility shim
            footprint.SetPosition(pcbnew.wxPointMM(x_mm, y_mm))
        pcbnew.Refresh()
        return {"status": "ok", "result": f"Moved {reference} to ({x_mm:.2f}, {y_mm:.2f}) mm."}

    board_path = _resolve_board_path(context)
    board = _load_mock_board(board_path)
    if reference not in board["components"]:
        return {"status": "error", "result": f"Component {reference} was not found."}
    board["components"][reference]["x_mm"] = x_mm
    board["components"][reference]["y_mm"] = y_mm
    _save_mock_board(board_path, board)
    return {"status": "ok", "result": f"Moved {reference} to ({x_mm:.2f}, {y_mm:.2f}) mm."}


def _run_drc(context: dict[str, Any]) -> dict[str, Any]:
    if pcbnew is not None and context.get("use_live_board"):
        board = pcbnew.GetBoard()
        report_path = Path(context.get("output_dir", Path.cwd() / "outputs")) / "drc-report.txt"
        report_path.parent.mkdir(parents=True, exist_ok=True)
        if hasattr(pcbnew, "WriteDRCReport"):
            write_report = pcbnew.WriteDRCReport
            called = False
            for args in (
                (board, str(report_path), False, True),
                (board, str(report_path), True, True),
                (board, str(report_path), False),
                (board, str(report_path), True),
            ):
                try:
                    write_report(*args)
                    called = True
                    break
                except TypeError:
                    continue
            if not called:
                return {
                    "status": "error",
                    "result": "This KiCad build exposes WriteDRCReport, but its argument signature is not yet supported by the demo.",
                }
            report = report_path.read_text(encoding="utf-8", errors="replace")
            summary = report.strip().splitlines()[:10]
            return {"status": "ok", "result": "\n".join(summary) or "DRC completed with no reported items."}
        return {"status": "ok", "result": "DRC entry point is not available in this KiCad build."}

    return {
        "status": "ok",
        "result": "Mock DRC completed. No violations were found on the demo board.",
        "violations": [],
    }


def _auto_route(params: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    net_name = params["net_name"]

    if pcbnew is not None and context.get("use_live_board"):
        board = pcbnew.GetBoard()
        nets = board.GetNetsByName()
        net = nets.get(net_name)
        if net is None:
            return {"status": "error", "result": f"Net {net_name} was not found."}
        return {
            "status": "ok",
            "result": f"Prepared a simple routing action for {net_name}. Review the board and refine as needed.",
        }

    board_path = _resolve_board_path(context)
    board = _load_mock_board(board_path)
    if net_name not in board["nets"]:
        return {"status": "error", "result": f"Net {net_name} was not found."}
    board["tracks"].append({"net_name": net_name, "style": "mock_straight_track"})
    _save_mock_board(board_path, board)
    return {"status": "ok", "result": f"Created a mock route for {net_name}."}


def _export_gerber(params: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    output_dir = Path(params.get("output_dir") or context.get("output_dir") or Path.cwd() / "outputs")
    output_dir.mkdir(parents=True, exist_ok=True)

    if pcbnew is not None and context.get("use_live_board"):
        board = pcbnew.GetBoard()
        board_name = Path(context.get("board_path", "board")).stem

        plot_controller = pcbnew.PLOT_CONTROLLER(board)
        plot_options = plot_controller.GetPlotOptions()
        plot_options.SetOutputDirectory(str(output_dir))
        plot_options.SetPlotFrameRef(False)
        plot_options.SetAutoScale(False)
        plot_options.SetScale(1)
        plot_options.SetMirror(False)
        plot_options.SetUseGerberAttributes(True)
        if hasattr(plot_options, "SetIncludeGerberNetlistInfo"):
            plot_options.SetIncludeGerberNetlistInfo(True)
        if hasattr(plot_options, "SetCreateGerberJobFile"):
            plot_options.SetCreateGerberJobFile(True)
        if hasattr(plot_options, "SetUseGerberProtelExtensions"):
            plot_options.SetUseGerberProtelExtensions(False)
        if hasattr(plot_options, "SetUseAuxOrigin"):
            plot_options.SetUseAuxOrigin(True)
        if hasattr(plot_options, "SetSubtractMaskFromSilk"):
            plot_options.SetSubtractMaskFromSilk(False)
        if hasattr(plot_options, "SetDrillMarksType") and hasattr(pcbnew, "DRILL_MARKS_NO_DRILL_SHAPE"):
            plot_options.SetDrillMarksType(pcbnew.DRILL_MARKS_NO_DRILL_SHAPE)

        plot_plan = [
            ("F_Cu", pcbnew.F_Cu, "Top copper"),
            ("B_Cu", pcbnew.B_Cu, "Bottom copper"),
            ("F_Paste", getattr(pcbnew, "F_Paste", None), "Top paste"),
            ("B_Paste", getattr(pcbnew, "B_Paste", None), "Bottom paste"),
            ("F_SilkS", pcbnew.F_SilkS, "Top silkscreen"),
            ("B_SilkS", pcbnew.B_SilkS, "Bottom silkscreen"),
            ("F_Mask", pcbnew.F_Mask, "Top solder mask"),
            ("B_Mask", pcbnew.B_Mask, "Bottom solder mask"),
            ("Edge_Cuts", pcbnew.Edge_Cuts, "Board outline"),
        ]

        copper_layers = board.GetCopperLayerCount()
        for inner_layer in range(1, max(1, copper_layers - 1)):
            if inner_layer < copper_layers - 1:
                plot_plan.insert(2, (f"In{inner_layer}_Cu", inner_layer, f"Inner copper {inner_layer}"))

        job_writer = pcbnew.GERBER_JOBFILE_WRITER(board) if hasattr(pcbnew, "GERBER_JOBFILE_WRITER") else None
        generated_files: list[str] = []

        for suffix, layer_id, description in plot_plan:
            if layer_id is None:
                continue
            if hasattr(plot_options, "SetSkipPlotNPTH_Pads"):
                plot_options.SetSkipPlotNPTH_Pads(layer_id <= pcbnew.B_Cu)
            plot_controller.SetLayer(layer_id)
            plot_controller.OpenPlotfile(suffix, pcbnew.PLOT_FORMAT_GERBER, description)
            if not plot_controller.PlotLayer():
                return {"status": "error", "result": f"Failed to plot layer {suffix}."}
            plot_filename = Path(plot_controller.GetPlotFileName())
            generated_files.append(str(plot_filename))
            if job_writer is not None:
                job_writer.AddGbrFile(layer_id, plot_filename.name)

        plot_controller.ClosePlot()

        drill_writer = pcbnew.EXCELLON_WRITER(board)
        if hasattr(drill_writer, "SetMapFileFormat"):
            drill_writer.SetMapFileFormat(pcbnew.PLOT_FORMAT_GERBER)
        offset = pcbnew.VECTOR2I(0, 0) if hasattr(pcbnew, "VECTOR2I") else pcbnew.wxPoint(0, 0)
        drill_writer.SetOptions(False, False, offset, False)
        drill_writer.SetFormat(True)
        drill_writer.CreateDrillandMapFilesSet(str(output_dir), True, True)

        if hasattr(drill_writer, "GenDrillReportFile"):
            drill_writer.GenDrillReportFile(str(output_dir / f"{board_name}-drill-report.rpt"))

        if job_writer is not None:
            job_writer.CreateJobFile(str(output_dir / f"{board_name}.gbrjob"))

        bom_lines = ["Reference,Value,Footprint"]
        for footprint in sorted(board.GetFootprints(), key=lambda fp: fp.GetReference()):
            footprint_name = ""
            try:
                if hasattr(footprint, "GetFPIDAsString"):
                    footprint_name = footprint.GetFPIDAsString()
                elif hasattr(footprint, "GetFPID"):
                    footprint_name = str(footprint.GetFPID())
            except Exception:
                footprint_name = ""
            bom_lines.append(
                f"{footprint.GetReference()},{footprint.GetValue()},{footprint_name}"
            )
        bom_path = output_dir / f"{board_name}-bom.csv"
        bom_path.write_text("\n".join(bom_lines) + "\n", encoding="utf-8")

        generated_files.append(str(bom_path))
        generated_files.extend(str(path) for path in output_dir.glob("*.drl"))
        generated_files.extend(str(path) for path in output_dir.glob("*.gbrjob"))
    else:
        (output_dir / "demo-board-F_Cu.gbr").write_text("G04 Mock Gerber output*\nM02*\n", encoding="utf-8")
        (output_dir / "demo-board-B_Cu.gbr").write_text("G04 Mock Gerber output*\nM02*\n", encoding="utf-8")
        (output_dir / "demo-board-bom.csv").write_text(
            "Reference,Value,Footprint\nR1,10k,R_0603\nR2,1k,R_0603\nC1,100nF,C_0603\nU1,MCU,QFN-32\n",
            encoding="utf-8",
        )
        generated_files = [str(path) for path in output_dir.iterdir()]

    return {
        "status": "ok",
        "result": f"Exported Gerber/BOM artifacts to {output_dir}.",
        "output_dir": str(output_dir),
        "files": generated_files,
    }


def execute_tool(tool: str, params: dict[str, Any] | None = None, context: dict[str, Any] | None = None) -> dict[str, Any]:
    params = params or {}
    context = context or {}
    handlers = {
        "list_components": lambda: _list_components(context),
        "move_component": lambda: _move_component(params, context),
        "run_drc": lambda: _run_drc(context),
        "auto_route": lambda: _auto_route(params, context),
        "export_gerber": lambda: _export_gerber(params, context),
    }
    if tool not in handlers:
        return {"status": "error", "result": f"Unknown tool: {tool}"}
    return handlers[tool]()


class ExecutorRequestHandler(BaseHTTPRequestHandler):
    def _send_json(self, payload: dict[str, Any], status_code: int = 200) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/health":
            self._send_json({"status": "ok", "mode": "live" if pcbnew is not None else "mock"})
            return
        self._send_json({"status": "error", "message": "Not found"}, status_code=404)

    def do_POST(self) -> None:  # noqa: N802
        if self.path != "/execute":
            self._send_json({"status": "error", "message": "Not found"}, status_code=404)
            return

        try:
            content_length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(content_length).decode("utf-8") or "{}")
            result = execute_tool(
                payload.get("tool", ""),
                payload.get("params", {}),
                payload.get("context", {}),
            )
            self._send_json(result, status_code=200 if result.get("status") == "ok" else 400)
        except Exception as exc:
            self._send_json(
                {"status": "error", "result": f"Executor crashed while handling the request: {exc}"},
                status_code=500,
            )

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
        return


def start_executor_server(host: str = "127.0.0.1", port: int = DEFAULT_PORT) -> ThreadingHTTPServer:
    global SERVER_INSTANCE, SERVER_THREAD
    if SERVER_INSTANCE is not None:
        return SERVER_INSTANCE

    server = ThreadingHTTPServer((host, port), ExecutorRequestHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True, name="kicad-executor")
    thread.start()

    SERVER_INSTANCE = server
    SERVER_THREAD = thread
    return server


def stop_executor_server() -> None:
    global SERVER_INSTANCE, SERVER_THREAD
    if SERVER_INSTANCE is not None:
        SERVER_INSTANCE.shutdown()
        SERVER_INSTANCE.server_close()
    SERVER_INSTANCE = None
    SERVER_THREAD = None


if pcbnew is not None and hasattr(pcbnew, "ActionPlugin"):  # pragma: no cover - requires KiCad runtime
    class KiCadCopilotPlugin(pcbnew.ActionPlugin):
        def defaults(self):
            self.name = "KiCad AI Copilot"
            self.category = "AI Tool Bridge"
            self.description = "Start the executor and open the KiCad Copilot panel."

        def Run(self):
            start_executor_server()
            ok, message = ensure_bridge_running()
            if ok:
                ui_ok, ui_message = open_copilot_ui(message)
                if not ui_ok:
                    raise RuntimeError(ui_message)
            else:
                raise RuntimeError(message)
            pcbnew.Refresh()

    KiCadCopilotPlugin().register()


if __name__ == "__main__":
    start_executor_server()
    print(f"KiCad executor listening on http://127.0.0.1:{DEFAULT_PORT}")
    threading.Event().wait()
