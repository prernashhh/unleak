"""Groq chat adapter. Only simulated HTTP is permitted before policy enforcement."""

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
        self._transport = transport

    async def complete(self, request: ChatCompletionRequest) -> ChatChoice:
        key = self._key.get_secret_value()
        if not isinstance(self._transport, httpx.MockTransport) or not key.strip():
            raise ProviderUnavailable

        payload = request.model_dump(exclude_none=True)
        if "max_tokens" in payload:
            payload["max_completion_tokens"] = payload.pop("max_tokens")
        try:
            async with httpx.AsyncClient(
                transport=self._transport, timeout=self._timeout, trust_env=False, follow_redirects=False
            ) as client:
                response = await client.post(
                    _ENDPOINT, headers={"Authorization": f"Bearer {key}"}, json=payload
                )
        except httpx.TimeoutException:
            raise ProviderTimeout from None
        except httpx.RequestError:
            raise ProviderUnavailable from None
        except Exception:
            raise ProviderError from None

        if response.status_code == 429:
            raise ProviderRateLimited
        if response.status_code in (408, 504):
            raise ProviderTimeout
        if response.status_code in (401, 403) or response.status_code >= 500:
            raise ProviderUnavailable
        if response.status_code != 200:
            raise ProviderError

        # Discard provider-specific metadata. Never propagate raw bodies or parsing errors.
        try:
            data = response.json()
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
            if result.index != 0:
                raise InvalidProviderResponse
            return result
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            raise InvalidProviderResponse from None
