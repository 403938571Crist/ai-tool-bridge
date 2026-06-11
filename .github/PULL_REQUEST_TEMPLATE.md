## Summary

- What changed?
- Why was it needed?

## Validation

- [ ] `python -m pytest tests/`
- [ ] `python -m compileall ai_tool_bridge soccer_command_bridge`

## Soccer Command Checks

- [ ] Not applicable
- [ ] `/health` returns `{"status":"ok"}`
- [ ] `/chat` returns expected `tool_call`
- [ ] Bulk command returns `requires_confirmation=true`

## Notes

- Any screenshots, caveats, or follow-up items
