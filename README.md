# ai-tool-bridge

`ai-tool-bridge` is a reusable bridge for tool-using LLM applications. It provides a small tool registry, a policy layer for domain routing, an SSE chat engine, and a FastAPI app factory that can be embedded into demos or desktop sidecars.

`ai-tool-bridge` 是一个面向 LLM 工具调用场景的可复用桥接框架。它提供轻量工具注册表、面向业务路由的策略层、SSE 对话引擎，以及可嵌入 Demo 或桌面侧车服务的 FastAPI 应用工厂。

## Highlights / 亮点

- Reusable bridge core for tool-driven chat workflows
- 可复用的工具驱动对话桥接核心
- Policy-based tool routing with explicit confirmation support
- 基于策略的工具路由，并支持显式确认
- SSE streaming for chat UX and tool-call handoff
- 用于聊天体验和工具切换的 SSE 流式输出
- Small enough for demos, structured enough for production experiments
- 既适合做 Demo，也足够支撑偏工程化的实验项目

## Install / 安装

```bash
pip install -e .[dev]
```

## Quick Start / 快速开始

1. Copy `config.example.json` to `config.json`.
1. 将 `config.example.json` 复制为 `config.json`。
2. Set your API key in `config.json` or through `KIMI_API_KEY` / `MOONSHOT_API_KEY`.
2. 在 `config.json` 中填写 API key，或通过 `KIMI_API_KEY` / `MOONSHOT_API_KEY` 环境变量提供。
3. Implement a policy by subclassing `BridgePolicy`.
3. 通过继承 `BridgePolicy` 实现你的业务策略。
4. Register tools with `ToolMeta`.
4. 使用 `ToolMeta` 注册工具。
5. Create and run a FastAPI app with `create_app(...)`.
5. 使用 `create_app(...)` 创建并运行 FastAPI 服务。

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

## Example / 示例

```python
from pathlib import Path

from ai_tool_bridge import BridgePolicy, ToolMeta, create_app, load_config, make_client, setup_logging


REGISTRY = {
    "example_tool": ToolMeta(
        name="example_tool",
        display="Example Tool",
        description="A demo tool for bridge applications.",
        requires_confirmation=False,
    )
}


class ExamplePolicy(BridgePolicy):
    registry = REGISTRY

    def build_system_prompt(self, context):
        return "You are a helpful assistant for a tool-driven application."


config = load_config(Path("."))
logger = setup_logging(config, "example_app")
client = make_client(config, logger)
app = create_app(ExamplePolicy(), config, logger, client, config["kimi_model"])
```

English:
This is the minimum setup: define a registry, implement a policy, load configuration, create an LLM client, and assemble the FastAPI app.

中文：
这是最小接入方式：定义工具注册表、实现策略类、加载配置、创建 LLM 客户端，然后组装 FastAPI 应用。

## Demo / 示例项目

- KiCad AI Copilot demo: [examples/kicad-ai-copilot/README.md](examples/kicad-ai-copilot/README.md)
- KiCad AI Copilot 示例：见 [examples/kicad-ai-copilot/README.md](examples/kicad-ai-copilot/README.md)

## Screenshot / 截图

![KiCad AI Copilot running inside KiCad](assets/showcase-cover-kicad-ai-copilot-live.png)

The screenshot shows the local KiCad Copilot panel alongside a live PCB editing session.

### Concept visual / 概念视觉

![Illustrative concept visual for ai-tool-bridge](assets/showcase-concept-ai-tool-bridge.png)

This is an illustrative project visual for the Showcase submission, not a product screenshot.

## Development / 开发

```bash
python -m pytest tests/
python -m pytest examples/kicad-ai-copilot/tests/
python -m compileall ai_tool_bridge examples/kicad-ai-copilot
```

English:
These commands validate the bridge core, the KiCad demo mock path, and a basic compile check.

中文：
这些命令用于验证 bridge 核心、KiCad Demo 的 mock 路径，以及基础编译检查。

## CI / CI

- `.github/workflows/pytest.yml`: runs the bridge core tests and a compile check for the package plus demo modules
- `.github/workflows/pytest.yml`：运行 bridge 核心测试，并检查包和 Demo 模块的可编译性
- `.github/workflows/kicad-integration.yml`: runs the KiCad demo mock/integration tests and plugin compile check
- `.github/workflows/kicad-integration.yml`：运行 KiCad Demo 的 mock/integration 测试，并检查执行插件的可编译性

English:
These workflows protect the reusable bridge logic and the demo's mock execution path. They do not replace manual verification on a real KiCad installation with `pcbnew`, GUI interaction, and actual board files.

中文：
这些工作流主要用于守住通用 bridge 逻辑以及 Demo 的 mock 执行链路。它们不能替代在真实 KiCad、`pcbnew`、GUI 交互和真实板文件环境下的人工验证。

## Open Source Notes / 开源说明

- Do not commit real API keys or local `config.json` files
- 不要提交真实 API key 或本地 `config.json`
- Do not vendor unrelated proprietary code into this repo
- 不要把无关的专有代码带入这个仓库
- Real KiCad validation should be documented separately from CI status
- 真实 KiCad 联调结果应与 CI 状态分开记录

## Contributing / 贡献

See [CONTRIBUTING.md](CONTRIBUTING.md) for local setup, test expectations, and PR guidance.

贡献方式、测试要求和 PR 建议见 [CONTRIBUTING.md](CONTRIBUTING.md)。
