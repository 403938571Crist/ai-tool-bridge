# KiCad AI Copilot Demo

启动、安装、端口检查和常见问题请看：[STARTUP.md](STARTUP.md)。

This demo shows how `ai-tool-bridge` can drive a KiCad workflow through natural language, an SSE bridge, and a local executor plugin.

这个示例展示了 `ai-tool-bridge` 如何通过自然语言、SSE bridge 和本地执行插件驱动 KiCad 工作流。

## What Is Included / 包含内容

- `kicad_tools.py`: tool registry and HTTP executor client
- `kicad_tools.py`：工具注册表和 HTTP 执行器客户端
- `kicad_policy.py`: KiCad-specific policy for the bridge engine
- `kicad_policy.py`：面向 KiCad 场景的 bridge 策略
- `kicad_executor_plugin.py`: KiCad-side HTTP executor plus hybrid launcher entry
- `kicad_executor_plugin.py`：KiCad 侧 HTTP 执行器，以及混合模式启动入口
- `main.py`: demo web app and bridge wiring
- `main.py`：Demo 网页和 bridge 启动入口
- `demo-board/`: sample board assets for UI and tests
- `demo-board/`：用于 UI 和测试的示例板文件

## Requirements / 环境要求

- Python 3.10+
- KiCad installed if you want live `pcbnew` execution
- A valid API key if you want LLM-driven routing

- Python 3.10+
- 如果你想验证真实 `pcbnew` 调用，需要先安装 KiCad
- 如果你想测试 LLM 驱动的工具选择，需要准备可用的 API key

## Setup / 安装配置

1. Install the root project:

```bash
pip install -e .[dev]
```

1. 安装根项目：

```bash
pip install -e .[dev]
```

2. Copy `config.example.json` to `config.json` inside this folder.
2. 将当前目录下的 `config.example.json` 复制为 `config.json`。
3. Update the API key and, if needed, adjust `board_path` and `executor_url`.
3. 填入 API key，并按需调整 `board_path` 和 `executor_url`。

## Run The Demo / 运行 Demo

### Mock Mode / Mock 模式

This mode does not require KiCad and is the fastest way to verify the full loop.

这种模式不依赖 KiCad，是验证整条链路最快的方式。

1. Start the executor:

```bash
python examples/kicad-ai-copilot/kicad_executor_plugin.py
```

2. In another terminal, start the demo app:

```bash
python examples/kicad-ai-copilot/main.py
```

3. Open:

```text
http://127.0.0.1:8000/chat
```

### Live KiCad Mode / 真实 KiCad 模式

1. Copy `kicad_executor_plugin.py` into your KiCad plugin directory.
1. 将 `kicad_executor_plugin.py` 复制到 KiCad 插件目录。
2. Open KiCad and load your `.kicad_pcb` board.
2. 打开 KiCad，并加载你的 `.kicad_pcb` 板文件。
3. Run `KiCad AI Copilot` from KiCad so the local executor starts on port `9002`.
3. 在 KiCad 中运行 `KiCad AI Copilot`，让本地执行器启动在 `9002` 端口。
4. Start the demo app:

```bash
python examples/kicad-ai-copilot/main.py
```

5. Visit `http://127.0.0.1:8000/chat`.
5. 打开 `http://127.0.0.1:8000/chat`。

### Hybrid Mode / 混合模式

Hybrid mode keeps execution inside KiCad and opens a native KiCad Copilot window first, with browser fallback only if the KiCad runtime cannot host the panel.

混合模式会把执行留在 KiCad 里，并优先打开一个 KiCad 原生 Copilot 窗口。只有当前 KiCad 运行环境无法承载该面板时，才会回退到浏览器。

1. Install `kicad_executor_plugin.py` into the KiCad plugins directory.
1. 将 `kicad_executor_plugin.py` 安装到 KiCad 插件目录。
2. Make sure `ai_tool_bridge_launcher.json` points to the correct bridge root, Python executable, and chat URL.
2. 确认 `ai_tool_bridge_launcher.json` 指向正确的 bridge 根目录、Python 可执行文件和聊天页地址。
3. Restart KiCad after updating the plugin.
3. 更新插件后重启 KiCad。
4. In KiCad, run `KiCad AI Copilot`.
4. 在 KiCad 中运行 `KiCad AI Copilot`。

Expected behavior / 预期行为：

- The plugin checks whether the bridge is already running.
- 插件会先检查 bridge 是否已经运行。
- If the bridge is down, it starts `main.py` automatically.
- 如果 bridge 没启动，它会自动拉起 `main.py`。
- Then it opens a native KiCad Copilot window and uses the same local bridge in the background.
- 然后它会打开一个 KiCad 原生 Copilot 窗口，后台继续复用同一个本地 bridge。
- If native panel creation fails in the current KiCad runtime, it falls back to `http://127.0.0.1:8000/chat`.
- 如果当前 KiCad 运行环境无法创建原生面板，它才会回退到 `http://127.0.0.1:8000/chat`。
- In the native panel, use `Ctrl+Enter` to send quickly, or use `打开浏览器` to switch to the web UI.
- 在原生面板中，可以用 `Ctrl+Enter` 快速发送，也可以点 `打开浏览器` 切到网页界面。

## Suggested Prompts / 建议提示词

- `列出所有元器件`
- `把 R1 移到 (50, 50)`
- `运行 DRC`
- `导出 Gerber`
- `Route Net-R1-R2`

## Validation Checklist / 验证清单

### Mock Mode / Mock 模式

1. `Executor` status becomes `mock` on the page.
1. 页面中的 `Executor` 状态显示为 `mock`。
2. `列出所有元器件` returns `R1, R2, C1, U1`.
2. `列出所有元器件` 能返回 `R1, R2, C1, U1`。
3. `把 R1 移到 (50, 50)` succeeds.
3. `把 R1 移到 (50, 50)` 可以成功执行。
4. `导出 Gerber` creates files under `demo-board/outputs`.
4. `导出 Gerber` 会在 `demo-board/outputs` 下生成文件。

### Live KiCad Mode / 真实 KiCad 模式

1. `列出所有元器件` matches the references visible in KiCad.
1. `列出所有元器件` 返回结果与 KiCad 中可见位号一致。
2. `把 R1 移到 (50, 50)` moves the footprint.
2. `把 R1 移到 (50, 50)` 会在 KiCad 中看到器件移动。
3. `运行 DRC` returns a DRC summary.
3. `运行 DRC` 会返回一段 DRC 摘要。
4. `导出 Gerber` writes artifacts to the output directory.
4. `导出 Gerber` 会向输出目录写入工艺文件。

### Hybrid Mode / 混合模式

1. `KiCad AI Copilot` launches even when `main.py` is not already running.
1. 即使 `main.py` 没有预先启动，`KiCad AI Copilot` 也能正常拉起。
2. A native KiCad Copilot window opens first.
2. 会优先打开一个 KiCad 原生 Copilot 窗口。
3. The executor continues to use the KiCad live board.
3. 执行器仍然连接 KiCad 当前打开的真实板文件。

## Tests / 测试

```bash
python -m pytest examples/kicad-ai-copilot/tests/
```

The mock-mode tests run without KiCad. Live `pcbnew` tests are skipped automatically when KiCad is unavailable.

Mock 模式测试不依赖 KiCad。真实 `pcbnew` 测试会在未安装 KiCad 时自动跳过。

## CI / CI

- `.github/workflows/pytest.yml`: validates the reusable bridge core and compiles the package plus demo modules
- `.github/workflows/kicad-integration.yml`: validates the KiCad demo mock/integration path and compiles the executor plugin

English:
These workflows help catch regressions in the bridge engine, demo wiring, and mock executor path. They do not replace manual validation on a real KiCad installation with `pcbnew`, GUI actions, and actual board files.

中文：
这些工作流主要用于发现 bridge 引擎、Demo 接线方式以及 mock 执行路径中的回归问题。它们不能替代在真实 KiCad、`pcbnew`、GUI 操作和真实板文件环境下的人工验证。
