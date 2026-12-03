"""OpenRouter gateway (OpenAI-compatible chat completions with tool calling; ADR-011).

Privacy and safety defaults (docs/AI_COPILOT.md §2, §6, §8): `provider.data_collection = deny`,
`require_parameters = true` (only endpoints that support tools), model fallbacks, timeouts.
The API key is read server-side from settings and never logged or returned.
"""

from __future__ import annotations

import contextlib
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

import httpx

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
MODELS_URL = "https://openrouter.ai/api/v1/models"
TRANSIENT = frozenset({429, 502, 503})
DEFAULT_MAX_TOKENS = 900

FailureKind = Literal["credits", "auth", "rate_limited", "unavailable", "timeout", "bad_request"]


_KIND_BY_STATUS: dict[int, FailureKind] = {
    402: "credits",
    401: "auth",
    403: "auth",
    429: "rate_limited",
    408: "timeout",
    504: "timeout",
}


def failure_kind(status: int | None) -> FailureKind:
    """Classify a failed call. 402 is OpenRouter's "insufficient credits" (it reserves max_tokens
    worth of credit before each call, so a low balance rejects requests that ask for more)."""
    if status is None:
        return "unavailable"
    if status in _KIND_BY_STATUS:
        return _KIND_BY_STATUS[status]
    return "bad_request" if 400 <= status < 500 else "unavailable"


class GatewayError(RuntimeError):
    """The model could not be reached or answered with an error.

    `status` and `kind` are safe to record and to explain to the investor; the message may hold
    provider text and is kept out of the investor's view.
    """

    def __init__(
        self, message: str, *, status: int | None = None, kind: FailureKind | None = None
    ) -> None:
        super().__init__(message)
        self.status = status
        self.kind: FailureKind = kind or failure_kind(status)


@dataclass
class ModelReply:
    content: str
    tool_calls: list[dict[str, Any]]
    model: str | None
    usage: dict[str, Any]
    finish_reason: str | None = None
    provider: str | None = field(default=None)


# model slug -> the request parameters OpenRouter lists for it (public catalogue, no key needed).
_SUPPORTED: dict[str, frozenset[str]] = {}


def supported_parameters(client: httpx.Client, model: str) -> frozenset[str] | None:
    """The parameters `model` accepts, or None if the catalogue could not be read.

    Needed because `require_parameters: true` makes OpenRouter drop every endpoint that does not
    support each parameter sent: e.g. Claude 5 models take no `temperature`, so sending it yields
    404 "No endpoints found". Cached per process; failures are not cached.
    """
    if model in _SUPPORTED:
        return _SUPPORTED[model]
    try:
        r = client.get(MODELS_URL, timeout=20.0)
        catalogue = r.json().get("data", []) if r.status_code == 200 else []
    except (httpx.HTTPError, ValueError, AttributeError):
        return None
    for m in catalogue if isinstance(catalogue, list) else []:
        if isinstance(m, dict) and isinstance(m.get("id"), str):
            _SUPPORTED[m["id"]] = frozenset(m.get("supported_parameters") or [])
    return _SUPPORTED.get(model)


class OpenRouterGateway:
    def __init__(
        self,
        api_key: str,
        model: str,
        fallbacks: list[str] | None = None,
        *,
        client: httpx.Client | None = None,
        timeout_s: float = 60.0,
        retries: int = 1,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        temperature: float | None = 0.2,
        reasoning_effort: str = "",
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not api_key or not model:
            raise GatewayError("The AI model is not configured.", kind="auth")
        self._key = api_key
        self.model = model
        self.fallbacks = [m for m in (fallbacks or []) if m and m != model]
        self._client = client or httpx.Client(timeout=timeout_s)
        self._retries = retries
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.reasoning_effort = reasoning_effort
        self._sleep = sleep

    def _accepts(self, param: str) -> bool:
        """True unless the catalogue says the model (or a fallback) does not take `param`."""
        for m in [self.model, *self.fallbacks]:
            params = supported_parameters(self._client, m)
            if params is not None and param not in params:
                return False
        return True

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        *,
        max_tokens: int | None = None,
    ) -> ModelReply:
        body: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "tools": tools,
            "tool_choice": "auto",
            "max_tokens": max_tokens or self.max_tokens,
            "provider": {"data_collection": "deny", "require_parameters": True},
        }
        # Low temperature for consistent wording, but only where the model accepts it.
        if self.temperature is not None and self._accepts("temperature"):
            body["temperature"] = self.temperature
        if self.reasoning_effort and self._accepts("reasoning"):
            body["reasoning"] = {"effort": self.reasoning_effort}
        if self.fallbacks:
            body["models"] = [self.model, *self.fallbacks]
        for attempt in range(self._retries + 1):
            try:
                r = self._client.post(
                    OPENROUTER_URL,
                    json=body,
                    headers={"Authorization": f"Bearer {self._key}", "X-Title": "Quantara"},
                )
            except httpx.TimeoutException as e:
                raise GatewayError("The AI service did not answer in time.", kind="timeout") from e
            except httpx.HTTPError as e:
                err = f"Could not reach the AI service ({e.__class__.__name__})."
                raise GatewayError(err, kind="unavailable") from e
            # Transient provider states (rate or credit check, upstream overload): one short retry.
            if r.status_code not in TRANSIENT or attempt == self._retries:
                break
            self._sleep(1.5 * (attempt + 1))
        if r.status_code != 200:
            detail = ""
            with contextlib.suppress(ValueError):
                detail = str(r.json().get("error", {}).get("message", ""))[:200]
            raise GatewayError(
                f"The AI service answered {r.status_code}. {detail}".strip(), status=r.status_code
            )
        data = r.json()
        choices = data.get("choices") or []
        if not choices:
            raise GatewayError("The AI service returned no answer.", kind="unavailable")
        msg = choices[0].get("message") or {}
        return ModelReply(
            content=msg.get("content") or "",
            tool_calls=list(msg.get("tool_calls") or []),
            model=data.get("model"),
            usage=dict(data.get("usage") or {}),
            finish_reason=choices[0].get("finish_reason"),
            provider=data.get("provider"),
        )
