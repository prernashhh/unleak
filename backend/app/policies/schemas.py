"""Policy configuration only. Category keys give each rule one unambiguous slot."""

from datetime import datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.detection.schemas import Finding

Action = Literal["block", "redact", "allow"]
ACTION_PRECEDENCE: tuple[Action, ...] = ("block", "redact", "allow")


class _Config(BaseModel):
    model_config = ConfigDict(
        strict=True, extra="forbid", frozen=True, hide_input_in_errors=True,
        revalidate_instances="always",
    )


class CredentialRule(_Config):
    enabled: bool = True
    action: Literal["block", "redact"] = "block"


class PIIRule(_Config):
    enabled: bool = True
    action: Action = "redact"


class InjectionRule(_Config):
    enabled: bool = True
    action: Literal["block", "allow"] = "block"
    threshold: float = Field(default=0.50, ge=0, le=1, allow_inf_nan=False)


class PolicyConfig(_Config):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = None
    is_enabled: bool = True
    priority: int = Field(default=100, ge=0, le=2_147_483_647)
    inspect_response: bool = True
    credential: CredentialRule = Field(default_factory=CredentialRule)
    pii: PIIRule = Field(default_factory=PIIRule)
    injection: InjectionRule = Field(default_factory=InjectionRule)

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @model_validator(mode="after")
    def require_active_rule(self) -> Self:
        if self.is_enabled and not any((self.credential.enabled, self.pii.enabled, self.injection.enabled)):
            raise ValueError("An enabled policy needs at least one enabled rule")
        return self


class StoredPolicy(_Config):
    id: UUID
    workspace_id: UUID
    created_at: datetime
    config: PolicyConfig


ReasonCode = Literal[
    "no_enabled_policy", "invalid_policy", "invalid_findings", "no_match",
    "credential_block", "credential_redact", "pii_block", "pii_redact", "pii_allow",
    "injection_block", "injection_allow",
]


class PolicyDecision(_Config):
    action: Action
    matched_policy_ids: tuple[UUID, ...] = ()
    reason_codes: tuple[ReasonCode, ...]
    redaction_findings: tuple[Finding, ...] = ()
