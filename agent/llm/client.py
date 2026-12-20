"""LLM client protocol and HTTP adapters (spec §7.1).

The LLM is kept strictly boxed in: it returns JSON objects only and never
writes SQL, touches the database, or chooses dispatch units. Both HTTP
adapters use `httpx` directly with temperature 0 and a 20-second timeout.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

import httpx

DEFAULT_TIMEOUT_S = 20.0
DEFAULT_ANTHROPIC_MODEL = "claude-3-5-sonnet-20241022"
DEFAULT_OPENAI_MODEL = "gpt-4o-mini"
DEFAULT_ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_OPENAI_BASE_URL = "https://api.openai.com/v1"

_CODE_FENCE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL)


class LLMError(RuntimeError):
    """Raised when an LLM request fails or returns unusable output."""


class LLMClient(Protocol):
    """Minimal JSON-completion interface shared by real and fake clients."""

    def complete_json(
        self, system: str, user: str, schema: dict[str, object]
    ) -> dict[str, object]:
        """Request a single JSON object matching ``schema``.

        Parameters
        ----------
        system : str
            System prompt describing the task and constraints.
        user : str
            User message (operator text, policy, or retry feedback).
        schema : dict[str, object]
            Expected JSON schema passed as guidance to the model.

        Returns
        -------
        dict[str, object]
            Parsed JSON object returned by the model.

        Raises
        ------
        LLMError
            On transport error, timeout, non-2xx status, or invalid JSON.

        Notes
        -----
        Pre: `system` and `user` are strings.
        Post: returns a JSON object (`dict`); never mutates the database.
        """
        ...


def _parse_json_object(raw: str) -> dict[str, object]:
    """Parse a JSON object, tolerating optional Markdown code fences."""
    cleaned = raw.strip()
    match = _CODE_FENCE.match(cleaned)
    if match:
        cleaned = match.group(1).strip()
    try:
        parsed: object = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise LLMError(f"model did not return valid JSON: {exc}") from exc
    if not isinstance(parsed, dict):
        raise LLMError(f"expected JSON object from model, got {type(parsed).__name__}")
    return parsed


@dataclass(frozen=True)
class RecordedCall:
    """One call captured by `FakeLLMClient` for test assertions."""

    system: str
    user: str
    schema: dict[str, object]


class FakeLLMClient:
    """Deterministic scripted LLM client for offline tests.

    AF: returns each entry of `responses` in order, raising entries that are
        exceptions, and logs every call in `calls`.
    RI: index >= 0.
    """

    def __init__(self, responses: Sequence[dict[str, object] | Exception]) -> None:
        self._responses: list[dict[str, object] | Exception] = list(responses)
        self._index = 0
        self.calls: list[RecordedCall] = []

    def complete_json(
        self, system: str, user: str, schema: dict[str, object]
    ) -> dict[str, object]:
        """Return the next scripted dict or raise the next scripted exception.

        Raises
        ------
        LLMError
            If scripted responses are exhausted or the next entry is an error.

        Notes
        -----
        Pre: none. Post: call is appended to `self.calls`.
        """
        self.calls.append(RecordedCall(system=system, user=user, schema=schema))
        if self._index >= len(self._responses):
            raise LLMError("FakeLLMClient responses exhausted")
        item = self._responses[self._index]
        self._index += 1
        if isinstance(item, Exception):
            raise item
        return dict(item)


class AnthropicClient:
    """Anthropic Messages API adapter using temperature 0 and 20s timeout."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str = DEFAULT_ANTHROPIC_MODEL,
        timeout_s: float = DEFAULT_TIMEOUT_S,
        endpoint: str = DEFAULT_ANTHROPIC_URL,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout_s = timeout_s
        self.endpoint = endpoint
        self._transport = transport

    def complete_json(
        self, system: str, user: str, schema: dict[str, object]
    ) -> dict[str, object]:
        """Send a JSON completion request to Anthropic Messages API.

        Raises
        ------
        LLMError
            On HTTP/network failure, timeout, or non-JSON model output.

        Notes
        -----
        Pre: `api_key` non-empty. Post: returns a parsed JSON object.
        """
        system_prompt = (
            f"{system}\n\nReturn ONLY a valid JSON object matching this schema:\n"
            f"{json.dumps(schema)}"
        )
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        payload: dict[str, object] = {
            "model": self.model,
            "max_tokens": 1024,
            "temperature": 0,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user}],
        }
        try:
            with httpx.Client(
                timeout=self.timeout_s, transport=self._transport
            ) as client:
                resp = client.post(self.endpoint, headers=headers, json=payload)
        except httpx.HTTPError as exc:
            raise LLMError(f"Anthropic request failed: {exc}") from exc

        if resp.status_code >= 400:
            raise LLMError(
                f"Anthropic API error HTTP {resp.status_code}: {resp.text[:200]}"
            )
        try:
            body: object = resp.json()
        except ValueError as exc:
            raise LLMError(f"Anthropic response was not JSON: {exc}") from exc
        if not isinstance(body, dict):
            raise LLMError("Anthropic response root was not a JSON object")
        content = body.get("content")
        if not isinstance(content, list) or not content:
            raise LLMError("Anthropic response missing content blocks")
        first = content[0]
        if not isinstance(first, dict) or not isinstance(first.get("text"), str):
            raise LLMError("Anthropic response content block missing text")
        return _parse_json_object(first["text"])


class OpenAICompatibleClient:
    """OpenAI-compatible `/chat/completions` adapter (OpenAI, Gemini, Groq, Ollama)."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str = DEFAULT_OPENAI_MODEL,
        base_url: str = DEFAULT_OPENAI_BASE_URL,
        timeout_s: float = DEFAULT_TIMEOUT_S,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout_s = timeout_s
        self._transport = transport

    def complete_json(
        self, system: str, user: str, schema: dict[str, object]
    ) -> dict[str, object]:
        """Send a JSON completion request to an OpenAI-compatible endpoint.

        Raises
        ------
        LLMError
            On HTTP/network failure, timeout, or non-JSON model output.

        Notes
        -----
        Pre: `base_url` points to the API root (e.g. ``https://api.openai.com/v1``).
        Post: returns a parsed JSON object.
        """
        system_prompt = (
            f"{system}\n\nReturn ONLY a valid JSON object matching this schema:\n"
            f"{json.dumps(schema)}"
        )
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload: dict[str, object] = {
            "model": self.model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user},
            ],
        }
        url = f"{self.base_url}/chat/completions"
        try:
            with httpx.Client(
                timeout=self.timeout_s, transport=self._transport
            ) as client:
                resp = client.post(url, headers=headers, json=payload)
        except httpx.HTTPError as exc:
            raise LLMError(f"OpenAI-compatible request failed: {exc}") from exc

        if resp.status_code >= 400:
            raise LLMError(
                f"OpenAI-compatible API error HTTP {resp.status_code}: {resp.text[:200]}"
            )
        try:
            body: object = resp.json()
        except ValueError as exc:
            raise LLMError(f"OpenAI-compatible response was not JSON: {exc}") from exc
        if not isinstance(body, dict):
            raise LLMError("OpenAI-compatible response root was not a JSON object")
        choices = body.get("choices")
        if not isinstance(choices, list) or not choices:
            raise LLMError("OpenAI-compatible response missing choices")
        first = choices[0]
        if not isinstance(first, dict):
            raise LLMError("OpenAI-compatible choice entry was not an object")
        message = first.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), str):
            raise LLMError("OpenAI-compatible response missing message content")
        return _parse_json_object(message["content"])


def client_from_env(
    env: Mapping[str, str] | None = None,
) -> LLMClient | None:
    """Build the configured `LLMClient` from environment variables.

    Parameters
    ----------
    env : Mapping[str, str], optional
        Environment mapping to read (defaults to `os.environ`).

    Returns
    -------
    LLMClient or None
        None when ``EDL_LLM_PROVIDER`` is unset or blank; otherwise the
        corresponding provider client.

    Raises
    ------
    ValueError
        If the provider is unknown or its required API key is missing.

    Notes
    -----
    Pre: none. Post: never reads keys from the repository or makes network calls.
    """
    source = env if env is not None else os.environ
    provider = source.get("EDL_LLM_PROVIDER", "").strip().lower()
    if not provider:
        return None
    if provider == "anthropic":
        api_key = source.get("ANTHROPIC_API_KEY", "").strip()
        if not api_key:
            raise ValueError("EDL_LLM_PROVIDER=anthropic requires ANTHROPIC_API_KEY")
        model = source.get("EDL_LLM_MODEL", "").strip() or DEFAULT_ANTHROPIC_MODEL
        return AnthropicClient(api_key=api_key, model=model)
    if provider == "openai_compatible":
        api_key = source.get("OPENAI_API_KEY", "").strip()
        if not api_key:
            raise ValueError(
                "EDL_LLM_PROVIDER=openai_compatible requires OPENAI_API_KEY"
            )
        model = source.get("EDL_LLM_MODEL", "").strip() or DEFAULT_OPENAI_MODEL
        base_url = source.get("EDL_LLM_BASE_URL", "").strip() or DEFAULT_OPENAI_BASE_URL
        return OpenAICompatibleClient(api_key=api_key, model=model, base_url=base_url)
    raise ValueError(
        f"unknown EDL_LLM_PROVIDER {provider!r}; expected 'anthropic' or "
        "'openai_compatible'"
    )
