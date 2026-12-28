from typing import Protocol

from app.gateway.schemas import ChatChoice, ChatCompletionRequest


class LLMProvider(Protocol):
    async def complete(self, request: ChatCompletionRequest) -> ChatChoice: ...
