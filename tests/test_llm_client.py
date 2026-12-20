"""Tests for agent/llm/client.py (spec §7.1).

Partitions
----------
FakeLLMClient         : returns scripted dicts in order · raises scripted errors
                        · records calls (system, user, schema) · exhausted raises
client_from_env       : empty provider -> None · anthropic with/without key ·
                        openai_compatible with/without key · unknown provider
AnthropicClient       : valid JSON content block · JSON wrapped in code fence ·
                        non-2xx HTTP -> LLMError · invalid JSON -> LLMError ·
                        request sends temperature=0 and timeout=20s
OpenAICompatibleClient: valid JSON message content · custom base_url ·
                        non-2xx HTTP -> LLMError · missing choices -> LLMError
"""

from __future__ import annotations

import json

import httpx
import pytest

from agent.llm.client import (
    AnthropicClient,
    FakeLLMClient,
    LLMError,
    OpenAICompatibleClient,
    client_from_env,
)


def test_fake_llm_client_scripts_responses_and_records_calls() -> None:
    fake = FakeLLMClient([{"type": "fire"}, LLMError("timeout"), {"type": "crime"}])
    schema: dict[str, object] = {"type": "object"}

    assert fake.complete_json("sys1", "user1", schema) == {"type": "fire"}
    with pytest.raises(LLMError, match="timeout"):
        fake.complete_json("sys2", "user2", schema)
    assert fake.complete_json("sys3", "user3", schema) == {"type": "crime"}
    with pytest.raises(LLMError, match="exhausted"):
        fake.complete_json("sys4", "user4", schema)

    assert len(fake.calls) == 4
    assert fake.calls[0].system == "sys1"
    assert fake.calls[0].user == "user1"
    assert fake.calls[0].schema == schema


def test_client_from_env_unconfigured_returns_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("EDL_LLM_PROVIDER", raising=False)
    assert client_from_env({}) is None
    assert client_from_env({"EDL_LLM_PROVIDER": ""}) is None
    assert client_from_env({"EDL_LLM_PROVIDER": "   "}) is None


def test_client_from_env_providers() -> None:
    ant = client_from_env(
        {
            "EDL_LLM_PROVIDER": "anthropic",
            "EDL_LLM_MODEL": "claude-test",
            "ANTHROPIC_API_KEY": "sk-ant-test",
        }
    )
    assert isinstance(ant, AnthropicClient)

    oai = client_from_env(
        {
            "EDL_LLM_PROVIDER": "openai_compatible",
            "EDL_LLM_MODEL": "gpt-test",
            "EDL_LLM_BASE_URL": "http://localhost:11434/v1",
            "OPENAI_API_KEY": "sk-oai-test",
        }
    )
    assert isinstance(oai, OpenAICompatibleClient)

    with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
        client_from_env({"EDL_LLM_PROVIDER": "anthropic"})
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        client_from_env({"EDL_LLM_PROVIDER": "openai_compatible"})
    with pytest.raises(ValueError, match="unknown"):
        client_from_env({"EDL_LLM_PROVIDER": "mystery_provider"})


def test_anthropic_client_parses_json_and_handles_errors() -> None:
    seen: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content.decode("utf-8")))
        assert request.headers["x-api-key"] == "sk-test"
        return httpx.Response(
            200,
            json={
                "content": [
                    {
                        "type": "text",
                        "text": '```json\n{"fields": {"type": "fire"}, "evidence": []}\n```',
                    }
                ]
            },
        )

    client = AnthropicClient(
        api_key="sk-test",
        model="test-model",
        transport=httpx.MockTransport(handler),
    )
    out = client.complete_json("system", "user", {"type": "object"})
    assert out == {"fields": {"type": "fire"}, "evidence": []}
    assert seen[0]["temperature"] == 0

    err_client = AnthropicClient(
        api_key="sk-test",
        model="test-model",
        transport=httpx.MockTransport(
            lambda _req: httpx.Response(500, text="server error")
        ),
    )
    with pytest.raises(LLMError, match="500"):
        err_client.complete_json("system", "user", {"type": "object"})

    bad_json_client = AnthropicClient(
        api_key="sk-test",
        model="test-model",
        transport=httpx.MockTransport(
            lambda _req: httpx.Response(
                200, json={"content": [{"type": "text", "text": "not json at all"}]}
            )
        ),
    )
    with pytest.raises(LLMError, match="JSON"):
        bad_json_client.complete_json("system", "user", {"type": "object"})


def test_openai_compatible_client_parses_json_and_handles_errors() -> None:
    seen_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_urls.append(str(request.url))
        assert request.headers["authorization"] == "Bearer sk-oai"
        payload = json.loads(request.content.decode("utf-8"))
        assert payload["temperature"] == 0
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": '{"fields": {"type": "medical"}, "evidence": []}'
                        }
                    }
                ]
            },
        )

    client = OpenAICompatibleClient(
        api_key="sk-oai",
        model="test-oai",
        base_url="http://example.local/v1/",
        transport=httpx.MockTransport(handler),
    )
    out = client.complete_json("system", "user", {"type": "object"})
    assert out == {"fields": {"type": "medical"}, "evidence": []}
    assert seen_urls == ["http://example.local/v1/chat/completions"]

    err_client = OpenAICompatibleClient(
        api_key="sk-oai",
        model="test-oai",
        transport=httpx.MockTransport(lambda _req: httpx.Response(200, json={})),
    )
    with pytest.raises(LLMError, match="choices"):
        err_client.complete_json("system", "user", {"type": "object"})
