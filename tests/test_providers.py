import logging

from ai_tool_bridge.providers import make_client


def test_make_client_allows_missing_api_key_for_fast_path_only_apps(monkeypatch):
    monkeypatch.delenv("KIMI_API_KEY", raising=False)
    monkeypatch.delenv("MOONSHOT_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    client = make_client({"kimi_api_key": "", "kimi_base_url": "https://api.example.test/v1"}, logging.getLogger("test.providers"))

    assert client.api_key == "missing-api-key"
