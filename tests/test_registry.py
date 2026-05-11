from ai_tool_bridge.registry import ToolMeta, get_anthropic_tools, get_openai_tools, get_tool_display, requires_confirmation


REGISTRY = {
    "example_tool": ToolMeta(
        name="example_tool",
        display="Example Tool",
        description="An example tool used for tests.",
        params_schema={
            "type": "object",
            "properties": {"value": {"type": "string"}},
            "required": ["value"],
        },
        requires_confirmation=False,
    ),
    "safe_write": ToolMeta(
        name="safe_write",
        display="Safe Write",
        description="A write action that should require confirmation.",
    ),
}


def test_get_openai_tools_uses_registry_subset():
    tools = get_openai_tools(REGISTRY, names=["example_tool"])

    assert len(tools) == 1
    assert tools[0]["function"]["name"] == "example_tool"
    assert tools[0]["function"]["parameters"]["required"] == ["value"]


def test_get_openai_tools_uses_empty_default_schema():
    tools = get_openai_tools(REGISTRY, names=["safe_write"])

    assert tools[0]["function"]["parameters"] == {
        "type": "object",
        "properties": {},
        "required": [],
    }


def test_get_anthropic_tools_uses_expected_shape():
    tools = get_anthropic_tools(REGISTRY)

    assert {tool["name"] for tool in tools} == {"example_tool", "safe_write"}
    assert all("input_schema" in tool for tool in tools)


def test_display_name_falls_back_to_name():
    assert get_tool_display(REGISTRY, "example_tool") == "Example Tool"
    assert get_tool_display(REGISTRY, "missing_tool") == "missing_tool"


def test_requires_confirmation_defaults_to_true():
    assert requires_confirmation(REGISTRY, "example_tool") is False
    assert requires_confirmation(REGISTRY, "safe_write") is True
    assert requires_confirmation(REGISTRY, "missing_tool") is True
