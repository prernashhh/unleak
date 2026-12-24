"""Async interface for single-choice text completions."""

from typing import Protocol

from app.gateway.schemas import ChatChoice, ChatCompletionRequest


class LLMProvider(Protocol):
    async def complete(self, request: ChatCompletionRequest) -> ChatChoice: ...
