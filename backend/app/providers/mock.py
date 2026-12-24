"""Local synthetic completions without prompt reflection or network I/O."""

from app.gateway.schemas import AssistantMessage, ChatChoice, ChatCompletionRequest


class MockProvider:
    async def complete(self, request: ChatCompletionRequest) -> ChatChoice:
        return ChatChoice(
            index=0,
            message=AssistantMessage(content="OK"),
            finish_reason="stop",
        )
