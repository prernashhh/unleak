"""In-memory inspection inputs and metadata-only findings."""

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator


class DetectionInput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)

    direction: Literal["request", "response"]
    messages: tuple[SecretStr, ...] = Field(min_length=1, repr=False, exclude=True)


class Finding(BaseModel):
    """Offsets are zero-based Python character indices, with an exclusive end."""

    model_config = ConfigDict(
        strict=True, frozen=True, extra="forbid", hide_input_in_errors=True,
        revalidate_instances="always",
    )

    detector: str = Field(pattern=r"^[a-z][a-z0-9_]{0,63}$")
    category: str = Field(pattern=r"^[A-Z][A-Z0-9_]{0,63}$")
    severity: Literal["low", "medium", "high", "critical"]
    confidence: float = Field(ge=0, le=1, allow_inf_nan=False)
    message_index: int | None = Field(default=None, ge=0)
    start: int | None = Field(default=None, ge=0)
    end: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def check_span(self) -> Self:
        if self.start is None and self.end is None:
            return self
        if self.message_index is None or self.start is None or self.end is None or self.end <= self.start:
            raise ValueError("A span requires a message index and ordered, nonempty bounds")
        return self

    def check_bounds(self, source: DetectionInput) -> None:
        if self.message_index is None:
            return
        if self.message_index >= len(source.messages):
            raise ValueError("Message index out of bounds")
        if self.end is not None and self.end > len(source.messages[self.message_index].get_secret_value()):
            raise ValueError("Span exceeds message length")
