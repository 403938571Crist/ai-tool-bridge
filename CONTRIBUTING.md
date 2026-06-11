# Contributing

Thanks for improving `soccer-ai-tool-bridge`.

感谢你参与改进 `soccer-ai-tool-bridge`。

## Local Setup / 本地环境

```bash
python -m pip install -e .[dev]
```

The soccer command bridge lives under `soccer_command_bridge/`.

soccer command bridge 位于 `soccer_command_bridge/`。

## Before Opening A PR / 提交 PR 前

Run these checks locally:

提交 PR 前请先在本地运行：

```bash
python -m pytest tests/
python -m compileall ai_tool_bridge soccer_command_bridge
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

## Soccer Boundary / Soccer 边界

- The bridge emits structured `tool_call` events only
- bridge 只输出结构化 `tool_call`
- Do not write the `soccer-review-server` database from this project
- 不要从本项目直接写 `soccer-review-server` 数据库
- Do not claim real player identity; keep candidate and anonymous-track wording
- 不要声称真实球员身份；保持候选和匿名 track 措辞

## Pull Requests / PR 建议

- Describe user-visible behavior changes clearly
- 清楚说明用户可见行为变化
- Mention the soccer command phrases and tool calls you validated
- 说明你验证过哪些 soccer 指令和 tool_call
