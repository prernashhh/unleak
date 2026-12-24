"""Synthetic chat contracts and HTTP boundary checks, without a provider."""

import json
from uuid import uuid4

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.auth import require_gateway_key
from app.api.chat import parse_chat_request
from app.config import Settings
from app.gateway.schemas import ChatCompletionRequest, ChatCompletionResponse, ErrorResponse
from app.main import create_app
from app.workspaces.keys import GatewayIdentity

PATH = "/contract-probe"
SECRET = "synthetic-private-value"
MESSAGE = {"role": "user", "content": SECRET}
VALID = {"model": "test-model", "messages": [MESSAGE]}


def make_client(**limits):
    app = create_app(Settings(env="test", default_model="test-model", **limits))

    @app.post(PATH)
    async def probe(body: ChatCompletionRequest = Depends(parse_chat_request)):
        return {"count": len(body.messages)}

    app.dependency_overrides[require_gateway_key] = lambda: GatewayIdentity(uuid4(), uuid4())
    return TestClient(app)


def test_text_request():
    payload = {
        **VALID,
        "messages": [{"role": role, "content": " hello "} for role in ("system", "user", "assistant")],
        "stream": False, "temperature": 2, "top_p": 0, "max_tokens": 1,
    }
    settings = Settings(default_model="test-model", max_messages=3, max_content_chars=7)
    parsed = ChatCompletionRequest.model_validate(payload, context=settings)
    assert parsed.model_dump() == payload
    assert make_client().post(PATH, json=payload).json() == {"count": 3}


@pytest.mark.parametrize("change", [
    {"model": SECRET}, {"messages": []}, {"stream": True}, {"stream": 0},
    {"tools": []}, {"functions": []}, {"tool_choice": "auto"}, {"function_call": None},
    {"messages": [{**MESSAGE, "tool_calls": []}]},
    {"messages": [{**MESSAGE, "role": "tool"}]},
    {"messages": [{**MESSAGE, "content": [{"type": "image_url", "image_url": SECRET}]}]},
    {"messages": [{**MESSAGE, "content": "  "}]},
    {"messages": [{**MESSAGE, SECRET: SECRET}]}, {SECRET: SECRET},
    {"temperature": -1}, {"temperature": 2.1}, {"top_p": 1.1},
    {"max_tokens": 0}, {"max_tokens": True}, {"max_tokens": "1"},
])
def test_rejected_requests_are_sanitized(change, caplog):
    response = make_client().post(PATH, json={**VALID, **change})
    assert response.status_code == 400
    assert ErrorResponse.model_validate(response.json()).error.type == "invalid_request_error"
    assert SECRET not in response.text + caplog.text


def test_body_limits_and_invalid_json(caplog):
    raw = json.dumps(VALID).encode()
    headers = {"Content-Type": "application/json; charset=utf-8"}
    client = make_client(max_request_bytes=len(raw), max_messages=1, max_content_chars=len(SECRET))
    assert client.post(PATH, content=raw, headers=headers).status_code == 200
    oversized = client.post(PATH, content=iter([raw, b" "]), headers=headers)
    assert oversized.status_code == 413
    assert oversized.json()["error"]["code"] == "request_too_large"
    invalid = client.post(PATH, content=raw[:-1], headers=headers)
    assert invalid.status_code == 400
    assert SECRET not in invalid.text + oversized.text + caplog.text
    assert client.post(PATH, content=raw).status_code == 415
    assert make_client(max_content_chars=3).post(PATH, json=VALID).status_code == 400
    too_many = {**VALID, "messages": [MESSAGE, MESSAGE]}
    assert make_client(max_messages=1).post(PATH, json=too_many).status_code == 400


def test_response_contract():
    choice = {"index": 0, "message": {"content": SECRET}, "finish_reason": "stop"}
    data = {
        "id": "chatcmpl-test", "created": 1, "model": "test-model", "choices": [choice],
        "usage": {"prompt_tokens": 1, "completion_tokens": 2, "total_tokens": 3},
    }
    result = ChatCompletionResponse.model_validate(data).model_dump()
    assert result["object"] == "chat.completion"
    assert result["choices"][0]["message"]["role"] == "assistant"
    with pytest.raises(ValidationError):
        ChatCompletionResponse.model_validate({**data, "choices": [{**choice, "finish_reason": "tool_calls"}]})
