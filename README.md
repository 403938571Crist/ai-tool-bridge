# soccer-ai-tool-bridge

`soccer-ai-tool-bridge` is the command bridge for the soccer MVP. It keeps a small reusable bridge core, then adds `soccer_command_bridge` to convert coach natural language into structured `tool_call` events for the review workbench.

`soccer-ai-tool-bridge` 是 soccer MVP 的 command bridge，用来把老师自然语言转换成前端和 `soccer-review-server` 可以执行的结构化 `tool_call`。

## Highlights / 亮点

- Reusable bridge core for tool-driven chat workflows
- 可复用的工具驱动对话桥接核心
- Policy-based tool routing with explicit confirmation support
- 基于策略的工具路由，并支持显式确认
- SSE streaming for chat UX and tool-call handoff
- 用于聊天体验和工具切换的 SSE 流式输出
- Small enough for the local MVP, structured enough for production experiments
- 足够轻量用于本地 MVP，也足够支撑偏工程化的实验项目
- Deterministic fast-path tool calls for common command-bar actions
- 常见 command bar 指令支持确定性 fast path，避免简单操作依赖 LLM

## Install / 安装

```bash
pip install -e .[dev]
```

## Quick Start / 快速开始

1. Copy `soccer_command_bridge/config.example.json` to `soccer_command_bridge/config.json`.
1. 将 `soccer_command_bridge/config.example.json` 复制为 `soccer_command_bridge/config.json`。
2. Set your API key in `config.json` or through `KIMI_API_KEY` / `MOONSHOT_API_KEY`.
2. 在 `config.json` 中填写 API key，或通过 `KIMI_API_KEY` / `MOONSHOT_API_KEY` 环境变量提供。
3. Start the soccer bridge:
3. 启动 soccer bridge：

```bash
python -m soccer_command_bridge.main
```

## Architecture / 架构说明

- `ai_tool_bridge.registry`: tool metadata and API format conversion helpers
- `ai_tool_bridge.registry`：工具元数据定义和 API 格式转换辅助函数
- `ai_tool_bridge.policy`: base policy surface for domain-specific behavior
- `ai_tool_bridge.policy`：面向业务场景的策略基类
- `ai_tool_bridge.engine`: three-phase SSE chat state machine
- `ai_tool_bridge.engine`：三阶段 SSE 对话状态机
- `ai_tool_bridge.server`: FastAPI app factory and runner
- `ai_tool_bridge.server`：FastAPI 应用工厂与启动入口
- `ai_tool_bridge.providers`: OpenAI-compatible client and retry wrapper
- `ai_tool_bridge.providers`：兼容 OpenAI 风格接口的客户端与重试封装

## Soccer Bridge / Soccer 桥接服务

- Soccer Coach Command bridge: [soccer_command_bridge/README.md](soccer_command_bridge/README.md)
- Soccer Coach Command 桥接服务：见 [soccer_command_bridge/README.md](soccer_command_bridge/README.md)

Run the soccer bridge on `127.0.0.1:8090`:

```bash
python -m soccer_command_bridge.main
```

The `/chat` endpoint emits `tool_call` or structured error SSE events for the soccer policy and propagates `X-Request-Id`. The `/tool/execute` endpoint forwards supported writes to `soccer-review-server` review APIs through `review_api_base_url`, using actor headers, `Idempotency-Key`, and review-server-owned `confirmation_token` values for confirmation-required tools. It does not write the review database directly, call `soccer-video-server`, implement a frontend, parse video artifacts, or identify real players.

## Development / 开发

```bash
python -m pytest tests/
python -m compileall ai_tool_bridge soccer_command_bridge
```

English:
These commands validate the bridge core, the soccer command bridge, and a basic compile check.

中文：
这些命令用于验证 bridge 核心、soccer command bridge，以及基础编译检查。

## CI / CI

- `.github/workflows/pytest.yml`: runs the bridge core tests and a compile check for the package plus soccer bridge modules
- `.github/workflows/pytest.yml`：运行 bridge 核心测试，并检查包和 Demo 模块的可编译性

English:
This workflow protects the reusable bridge logic and the soccer command bridge.

中文：
这个 workflow 主要用于守住通用 bridge 逻辑和 soccer command bridge。

## Open Source Notes / 开源说明

- Do not commit real API keys or local `config.json` files
- 不要提交真实 API key 或本地 `config.json`
- Do not vendor unrelated proprietary code into this repo
- 不要把无关的专有代码带入这个仓库

## Contributing / 贡献

See [CONTRIBUTING.md](CONTRIBUTING.md) for local setup, test expectations, and PR guidance.

贡献方式、测试要求和 PR 建议见 [CONTRIBUTING.md](CONTRIBUTING.md)。
