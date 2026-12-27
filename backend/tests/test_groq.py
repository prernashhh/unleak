"""Offline HTTP contract tests with synthetic inputs only."""

import asyncio
import json
import traceback

import httpx
import pytest

from app.api.chat import provider_error_response
from app.config import Settings
from app.gateway.schemas import ChatCompletionRequest
from app.gateway.service import complete_chat
from app.providers.errors import (
    InvalidProviderResponse,
    ProviderError,
    ProviderRateLimited,
    ProviderTimeout,
    ProviderUnavailable,
)
from app.providers.groq import GroqProvider

KEY = "synthetic-groq-credential"
PRIVATE = "synthetic-private-message"
CHOICE = {
    "index": 0, "finish_reason": "stop",
    "message": {"role": "assistant", "content": "Synthetic reply"},
}


@pytest.fixture
def settings(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", KEY)
    return Settings(default_model="synthetic-model", provider_timeout_seconds=2)


def run(settings, transport):
    request = ChatCompletionRequest.model_validate({
        "model": settings.default_model,
        "messages": [{"role": "user", "content": PRIVATE}],
        "temperature": 0.5, "top_p": 0.9, "max_tokens": 32,
    }, context=settings)
    provider = GroqProvider(settings, transport=transport)
    return asyncio.run(complete_chat(provider, request, settings.provider_timeout_seconds))


def test_groq_contract(settings, caplog):
    caplog.set_level("DEBUG")
    requests = []

    def reply(request):
        requests.append(request)
        return httpx.Response(200, json={
            "object": "chat.completion", "choices": [CHOICE], "x_groq": {"id": PRIVATE},
        })

    result = run(settings, httpx.MockTransport(reply))
    request, = requests
    assert request.method == "POST"
    assert str(request.url) == "https://api.groq.com/openai/v1/chat/completions"
    assert request.headers["authorization"] == f"Bearer {KEY}"
    assert request.extensions["timeout"]["read"] == 2
    assert json.loads(request.content) == {
        "model": "synthetic-model", "stream": False,
        "messages": [{"role": "user", "content": PRIVATE}],
        "temperature": 0.5, "top_p": 0.9, "max_completion_tokens": 32,
    }
    assert result.choices[0].model_dump() == CHOICE
    for sensitive in (KEY, PRIVATE):
        assert sensitive not in caplog.text + result.model_dump_json() + repr(settings) + settings.model_dump_json()


@pytest.mark.parametrize(("status", "failure", "mapped"), [
    (401, ProviderUnavailable, 503), (403, ProviderUnavailable, 503),
    (402, ProviderUnavailable, 503),
    (429, ProviderRateLimited, 429), (503, ProviderUnavailable, 503),
    (504, ProviderTimeout, 504), (307, ProviderError, 502),
    (httpx.ReadTimeout, ProviderTimeout, 504), (httpx.ConnectError, ProviderUnavailable, 503),
])
def test_groq_failures(settings, caplog, status, failure, mapped):
    caplog.set_level("DEBUG")
    calls = []

    class Transport(httpx.MockTransport):
        async def aclose(self):
            calls.append("closed")
            await super().aclose()

    def fail(request):
        calls.append("post")
        if isinstance(status, type):
            raise status(f"{PRIVATE} {KEY}", request=request)
        return httpx.Response(status, text=f"{PRIVATE} {KEY}", headers={"location": "https://invalid.test/"})

    with pytest.raises(failure) as caught:
        run(settings, Transport(fail))
    assert calls == ["post", "closed"]
    error = provider_error_response(caught.value)
    assert error.status == mapped
    for sensitive in (PRIVATE, KEY):
        assert sensitive not in caplog.text + error.body.model_dump_json() + "".join(
            traceback.format_exception(caught.value)
        )


@pytest.mark.parametrize("body", [
    PRIVATE, "{}", "null", " " * 65536 + json.dumps({"object": "chat.completion", "choices": [CHOICE]}),
    json.dumps({"object": "chat.completion", "choices": []}),
    json.dumps({"object": "chat.completion", "choices": [CHOICE, CHOICE]}),
    json.dumps({"object": "chat.completion", "choices": [{**CHOICE, "message": {"content": PRIVATE}}]}),
])
def test_malformed_response(settings, body, caplog):
    with pytest.raises(InvalidProviderResponse) as caught:
        run(settings, httpx.MockTransport(lambda _: httpx.Response(200, text=body)))
    assert PRIVATE not in caplog.text + "".join(traceback.format_exception(caught.value))


def test_no_live_transport_or_missing_key(settings, monkeypatch):
    with pytest.raises(ProviderUnavailable):
        run(settings, None)
    monkeypatch.setenv("GROQ_API_KEY", "")
    with pytest.raises(ProviderUnavailable):
        run(Settings(), httpx.MockTransport(lambda _: pytest.fail("Unexpected request")))
