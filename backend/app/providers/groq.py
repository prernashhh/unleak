"""Fixed-endpoint Groq adapter with one-shot dispatch after audit reservation."""

import json
import re

import httpx

from app.config import Settings
from app.gateway.schemas import ChatChoice, ChatCompletionRequest
from app.providers.errors import (
    InvalidProviderResponse,
    ProviderError,
    ProviderRateLimited,
    ProviderTimeout,
    ProviderUnavailable,
)

_ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"


class GroqProvider:
    def __init__(self, settings: Settings, *, transport: httpx.MockTransport | None = None):
        self._key = settings.groq_api_key
        self._timeout = settings.provider_timeout_seconds
        self._max_tokens = settings.groq_max_tokens
        self._transport = transport
        self._model = settings.default_model
        self._enabled = (
            settings.external_forwarding_enabled
            and settings.default_provider == "groq"
            and self._model != "mock-echo-v1"
            and bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,119}", self._model))
            and (settings.env != "test" or isinstance(transport, httpx.MockTransport))
        )
        self._reserved = False

    def require_configured(self, model: str) -> None:
        key = self._key.get_secret_value()
        if (
            not self._enabled or model != self._model
            or not re.fullmatch(r"[!-~]+", key) or key in model
        ):
            raise ProviderUnavailable

    def mark_reserved(self) -> None:
        """Called only after the gateway has committed this request's reservation."""
        self._reserved = True

    async def complete(self, request: ChatCompletionRequest) -> ChatChoice:
        key = self._key.get_secret_value()
        if not isinstance(self._transport, httpx.MockTransport):
            self.require_configured(request.model)
            if not self._reserved:
                raise ProviderUnavailable
            self._reserved = False
        if not key.strip():
            raise ProviderUnavailable

        payload = request.model_dump(exclude_none=True)
        payload["max_completion_tokens"] = min(payload.pop("max_tokens", self._max_tokens), self._max_tokens)
        try:
            async with httpx.AsyncClient(
                transport=self._transport, timeout=self._timeout, trust_env=False, follow_redirects=False
            ) as client:
                async with client.stream(
                    "POST", _ENDPOINT, headers={"Authorization": f"Bearer {key}", "Accept-Encoding": "identity"},
                    json=payload,
                ) as response:
                    if response.status_code == 429:
                        raise ProviderRateLimited
                    if response.status_code in (408, 504):
                        raise ProviderTimeout
                    if response.status_code in (401, 402, 403) or response.status_code >= 500:
                        raise ProviderUnavailable
                    if response.status_code != 200:
                        raise ProviderError
                    if response.headers.get("content-encoding", "identity") != "identity":
                        raise InvalidProviderResponse
                    body = bytearray()
                    async for chunk in response.aiter_bytes():
                        if len(body) + len(chunk) > 65536:
                            raise InvalidProviderResponse
                        body.extend(chunk)
        except ProviderError:
            raise
        except httpx.TimeoutException:
            raise ProviderTimeout from None
        except httpx.RequestError:
            raise ProviderUnavailable from None
        except Exception:
            raise ProviderError from None

        # Discard provider-specific metadata. Never propagate raw bodies or parsing errors.
        try:
            data = json.loads(body)
            choices = data["choices"]
            if data["object"] != "chat.completion" or not isinstance(choices, list) or len(choices) != 1:
                raise InvalidProviderResponse
            choice = choices[0]
            message = choice["message"]
            if message.get("tool_calls") or message.get("function_call"):
                raise InvalidProviderResponse
            result = ChatChoice.model_validate({
                "index": choice["index"],
                "finish_reason": choice["finish_reason"],
                "message": {"role": message["role"], "content": message["content"]},
            })
            if result.index != 0 or not result.message.content.strip() or key in result.message.content:
                raise InvalidProviderResponse
            return result
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            raise InvalidProviderResponse from None
