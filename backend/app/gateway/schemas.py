"""Non-streaming text subset of the chat completions API."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator

from app.config import get_settings


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class ChatMessage(Contract):
    role: Literal["system", "user", "assistant"]
    content: str = Field(min_length=1, repr=False)

    @field_validator("content")
    @classmethod
    def validate_content(cls, value: str, info: ValidationInfo) -> str:
        settings = info.context or get_settings()
        if not value.strip() or len(value) > settings.max_content_chars:
            raise ValueError("Invalid message length")
        return value


class ChatCompletionRequest(Contract):
    model: str
    messages: list[ChatMessage] = Field(min_length=1, repr=False)
    stream: bool = False
    temperature: float | None = Field(default=None, ge=0, le=2)
    top_p: float | None = Field(default=None, ge=0, le=1)
    max_tokens: int | None = Field(default=None, gt=0)

    @field_validator("max_tokens")
    @classmethod
    def limit_groq_completion(cls, value: int | None, info: ValidationInfo) -> int | None:
        settings = info.context or get_settings()
        if settings.default_provider == "groq" and value is not None and value > settings.groq_max_tokens:
            raise ValueError("Completion limit exceeded")
        return value

    @field_validator("model")
    @classmethod
    def validate_model(cls, value: str, info: ValidationInfo) -> str:
        if not value.strip() or value != (info.context or get_settings()).default_model:
            raise ValueError("Unsupported model")
        return value

    @field_validator("messages", mode="before")
    @classmethod
    def limit_messages(cls, value: object, info: ValidationInfo) -> object:
        if isinstance(value, list) and len(value) > (info.context or get_settings()).max_messages:
            raise ValueError("Too many messages")
        return value

    @field_validator("stream")
    @classmethod
    def reject_streaming(cls, value: bool) -> bool:
        if value:
            raise ValueError("Streaming is unsupported")
        return value


class AssistantMessage(Contract):
    model_config = ConfigDict(revalidate_instances="always")
    role: Literal["assistant"] = "assistant"
    content: str = Field(repr=False)


class ChatChoice(Contract):
    model_config = ConfigDict(revalidate_instances="always")
    index: int = Field(ge=0)
    message: AssistantMessage
    finish_reason: Literal["stop", "length", "content_filter"]


class TokenUsage(Contract):
    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)
    total_tokens: int = Field(ge=0)


class ChatCompletionResponse(Contract):
    id: str = Field(min_length=1)
    object: Literal["chat.completion"] = "chat.completion"
    created: int = Field(ge=0)
    model: str = Field(min_length=1)
    choices: list[ChatChoice] = Field(min_length=1)
    usage: TokenUsage | None = None


class ErrorDetail(Contract):
    message: str
    type: Literal[
        "invalid_request_error",
        "authentication_error",
        "policy_error",
        "server_error",
        "rate_limit_error",
    ]
    param: str | None = None
    code: str


class ErrorResponse(Contract):
    error: ErrorDetail
