# Contributing

Thanks for improving `ai-tool-bridge`.

感谢你参与改进 `ai-tool-bridge`。

## Local Setup / 本地环境

```bash
python -m pip install -e .[dev]
```

For the KiCad demo, use the files under `examples/kicad-ai-copilot/`.

如需验证 KiCad Demo，请使用 `examples/kicad-ai-copilot/` 下的文件。

## Before Opening A PR / 提交 PR 前

Run these checks locally:

提交 PR 前请先在本地运行：

```bash
python -m pytest tests/
python -m pytest examples/kicad-ai-copilot/tests/
python -m compileall ai_tool_bridge examples/kicad-ai-copilot
```

## Scope / 变更范围

- Keep changes focused and easy to review
- 让改动保持聚焦，便于审阅
- Prefer adding or updating tests when behavior changes
- 行为发生变化时，尽量补充或更新测试
- Do not commit secrets, real API keys, or machine-specific config files
- 不要提交密钥、真实 API key 或带有本机信息的配置文件
- Do not introduce proprietary code or copied vendor content without permission
- 未经许可，不要引入专有代码或复制第三方受限内容

## KiCad-Specific Notes / KiCad 相关说明

- CI only validates the mock path and basic import/compile coverage
- CI 只验证 mock 路径和基础导入/编译覆盖
- Real `pcbnew` and GUI behavior still require manual validation on a KiCad installation
- 真实 `pcbnew` 与 GUI 行为仍需在安装了 KiCad 的环境中人工验证

## Pull Requests / PR 建议

- Describe user-visible behavior changes clearly
- 清楚说明用户可见行为变化
- Mention any manual KiCad validation you performed
- 说明你做过哪些 KiCad 人工验证
- Include screenshots when the native panel UI changes
- 原生面板 UI 有变化时，建议附上截图
