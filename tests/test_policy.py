from ai_tool_bridge.policy import BridgePolicy
from ai_tool_bridge.registry import ToolMeta


class ExamplePolicy(BridgePolicy):
    registry = {
        "example_tool": ToolMeta(
            name="example_tool",
            display="Example Tool",
            description="An example tool.",
            requires_confirmation=False,
        )
    }
    final_tools = {"example_tool"}
    chain_tools = {"chain_tool"}

    def build_system_prompt(self, context: dict | None) -> str:
        return f"context={context!r}"


def test_policy_registry_helpers_delegate_to_registry_functions():
    policy = ExamplePolicy()

    assert policy.get_tool_display("example_tool") == "Example Tool"
    assert policy.requires_confirmation("example_tool") is False
    assert policy.get_openai_tools()[0]["function"]["name"] == "example_tool"
    assert policy.get_anthropic_tools()[0]["name"] == "example_tool"


def test_policy_default_hooks_are_safe():
    policy = ExamplePolicy()

    assert policy.select_tool_names([], None, None) is None
    assert policy.fallback_tool_name([], None) is None
    assert policy.two_phase_nav([], None, None) is None
    assert policy.fast_path_text([], None, None) is None


def test_base_policy_requires_system_prompt_override():
    policy = BridgePolicy()

    try:
        policy.build_system_prompt(None)
    except NotImplementedError:
        pass
    else:
        raise AssertionError("BridgePolicy.build_system_prompt should require an override")
