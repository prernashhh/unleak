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


class CredentialRuleUpdate(_Config):
    enabled: bool | None = None
    action: Literal["block", "redact"] | None = None


class PIIRuleUpdate(_Config):
    enabled: bool | None = None
    action: Action | None = None


class InjectionRuleUpdate(_Config):
    enabled: bool | None = None
    action: Literal["block", "allow"] | None = None
    threshold: float | None = Field(default=None, ge=0, le=1, allow_inf_nan=False)


class PolicyUpdate(_Config):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = None
    is_enabled: bool | None = None
    priority: int | None = Field(default=None, ge=0, le=2_147_483_647)
    inspect_response: bool | None = None
    credential: CredentialRuleUpdate | None = None
    pii: PIIRuleUpdate | None = None
    injection: InjectionRuleUpdate | None = None

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


def merge_policy_config(existing: PolicyConfig, patch: PolicyUpdate) -> PolicyConfig:
    """Apply a partial policy update and revalidate against PolicyConfig invariants."""
    patch_data = patch.model_dump(exclude_unset=True)
    merged: dict[str, object] = {
        "name": existing.name,
        "description": existing.description,
        "is_enabled": existing.is_enabled,
        "priority": existing.priority,
        "inspect_response": existing.inspect_response,
        "credential": existing.credential.model_dump(),
        "pii": existing.pii.model_dump(),
        "injection": existing.injection.model_dump(),
    }
    for field in ("name", "description", "is_enabled", "priority", "inspect_response"):
        if field in patch_data:
            merged[field] = patch_data[field]
    for rule_key in ("credential", "pii", "injection"):
        if rule_key in patch_data and patch_data[rule_key] is not None:
            current_rule = dict(merged[rule_key])  # type: ignore[arg-type]
            current_rule.update(patch_data[rule_key])
            merged[rule_key] = current_rule
    return PolicyConfig.model_validate(merged)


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
