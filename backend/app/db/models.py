"""Approved Phase 0/1B PostgreSQL ORM models for Sieve."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Double,
    FetchedValue,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Workspace(Base):
    """Tenant boundary for keys, policies, provider configs, and audit events."""

    __tablename__ = "workspaces"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    last_request_number: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    api_keys: Mapped[list[ApiKey]] = relationship(
        back_populates="workspace", cascade="all, delete-orphan"
    )
    provider_configs: Mapped[list[ProviderConfig]] = relationship(
        back_populates="workspace", cascade="all, delete-orphan"
    )
    policies: Mapped[list[Policy]] = relationship(
        back_populates="workspace", cascade="all, delete-orphan"
    )
    security_events: Mapped[list[SecurityEvent]] = relationship(
        back_populates="workspace", cascade="all, delete-orphan"
    )


class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    issuer: Mapped[str | None] = mapped_column(String(64))
    subject: Mapped[str | None] = mapped_column(String(255))
    email: Mapped[str] = mapped_column(String(320))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_login_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        UniqueConstraint("issuer", "subject"),
        CheckConstraint("issuer = 'https://accounts.google.com'", name="google"),
        CheckConstraint("btrim(subject) <> '' AND btrim(email) <> ''", name="identity"),
        CheckConstraint("(issuer IS NULL) = (subject IS NULL)", name="identity_pair"),
    )


class UserIdentity(Base):
    __tablename__ = "user_identities"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    provider: Mapped[str] = mapped_column(String(16))
    issuer: Mapped[str] = mapped_column(String(64))
    subject: Mapped[str] = mapped_column(String(255))
    linked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        UniqueConstraint("issuer", "subject"),
        UniqueConstraint("user_id", "provider"),
        CheckConstraint(
            "provider = 'google' AND issuer = 'https://accounts.google.com' AND btrim(subject) <> ''",
            name="google",
        ),
    )


class PasswordCredential(Base):
    __tablename__ = "password_credentials"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    login_email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        CheckConstraint("login_email = lower(login_email)", name="normalized"),
        CheckConstraint("password_hash LIKE '$argon2id$%'", name="argon2id"),
    )


class RateLimit(Base):
    """Fixed-window counters. Buckets are keyed digests, never addresses."""

    __tablename__ = "rate_limits"
    scope: Mapped[str] = mapped_column(String(32), primary_key=True)
    bucket_digest: Mapped[bytes] = mapped_column(LargeBinary, primary_key=True)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    count: Mapped[int] = mapped_column(Integer)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        Index("ix_rate_limits_expires_at", "expires_at"),
        CheckConstraint("octet_length(bucket_digest) = 32", name="bucket_digest"),
        CheckConstraint("count > 0 AND expires_at > window_start", name="window"),
    )


class PendingRegistration(Base):
    """A signup that has no user, workspace or session until its email is verified."""

    __tablename__ = "pending_registrations"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    email: Mapped[str] = mapped_column(String(320))
    password_hash: Mapped[str] = mapped_column(String(255))
    token_digest: Mapped[bytes] = mapped_column(LargeBinary, unique=True)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        Index("ix_pending_registrations_email", "email"),
        Index("ix_pending_registrations_expires_at", "expires_at"),
        CheckConstraint("email = lower(email)", name="normalized"),
        CheckConstraint("password_hash LIKE '$argon2id$%'", name="argon2id"),
        CheckConstraint("octet_length(token_digest) = 32", name="token_digest"),
        CheckConstraint("expires_at > issued_at AND expires_at <= issued_at + interval '24 hours'", name="expiry"),
    )


class ConsolePassword(Base):
    __tablename__ = "console_passwords"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    login_email: Mapped[str] = mapped_column(String(320), unique=True)
    salt: Mapped[bytes] = mapped_column(LargeBinary)
    scrypt_hash: Mapped[bytes] = mapped_column(LargeBinary)
    __table_args__ = (
        CheckConstraint("octet_length(salt) = 16 AND octet_length(scrypt_hash) = 32", name="lengths"),
    )


class WorkspaceMember(Base):
    __tablename__ = "workspace_members"
    workspace_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    role: Mapped[str] = mapped_column(String(16))
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        Index("ix_workspace_members_user_id", "user_id"),
        CheckConstraint("role IN ('owner', 'editor', 'viewer')", name="role"),
    )


class OAuthAttempt(Base):
    __tablename__ = "oauth_attempts"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    state_digest: Mapped[bytes] = mapped_column(LargeBinary, unique=True)
    nonce_digest: Mapped[bytes] = mapped_column(LargeBinary)
    binding_digest: Mapped[bytes] = mapped_column(LargeBinary)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        Index("ix_oauth_attempts_expires_at", "expires_at"),
        CheckConstraint("expires_at > issued_at AND expires_at <= issued_at + interval '5 minutes'", name="expiry"),
        CheckConstraint("consumed_at >= issued_at AND consumed_at < expires_at", name="consumed"),
        CheckConstraint("octet_length(state_digest) = 32", name="state_digest"),
        CheckConstraint("octet_length(nonce_digest) = 32", name="nonce_digest"),
        CheckConstraint("octet_length(binding_digest) = 32", name="binding_digest"),
    )


class ConsoleSession(Base):
    __tablename__ = "console_sessions"
    google_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    workspace_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    kind: Mapped[str] = mapped_column(String(16))
    token_digest: Mapped[bytes] = mapped_column(LargeBinary, unique=True)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    idle_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    absolute_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        ForeignKeyConstraint(["workspace_id", "user_id"], ["workspace_members.workspace_id", "workspace_members.user_id"], ondelete="CASCADE"),
        Index("ix_console_sessions_user_id", "user_id"),
        Index("ix_console_sessions_idle_expires_at", "idle_expires_at"),
        CheckConstraint("kind = 'member'", name="member"),
        CheckConstraint("issued_at <= last_seen_at AND last_seen_at < idle_expires_at AND idle_expires_at <= absolute_expires_at", name="lifetime"),
        CheckConstraint("idle_expires_at <= last_seen_at + interval '30 minutes'", name="idle"),
        CheckConstraint("absolute_expires_at <= issued_at + interval '12 hours'", name="absolute"),
        CheckConstraint("revoked_at >= issued_at", name="revoked"),
        CheckConstraint("octet_length(token_digest) = 32", name="token_digest"),
    )


class ApiKey(Base):
    """Hashed client gateway credentials scoped to a workspace."""

    __tablename__ = "api_keys"
    __table_args__ = (
        Index("ix_api_keys_key_prefix", "key_prefix"),
        Index("ix_api_keys_workspace_id_is_active", "workspace_id", "is_active"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    key_prefix: Mapped[str] = mapped_column(String(16), nullable=False)
    key_hash: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    last_used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    workspace: Mapped[Workspace] = relationship(back_populates="api_keys")


class ProviderConfig(Base):
    """Non-secret upstream LLM provider selection and model defaults per workspace."""

    __tablename__ = "provider_configs"
    __table_args__ = (
        CheckConstraint(
            "provider_type IN ('mock', 'groq')",
            name="provider_type_valid",
        ),
        UniqueConstraint(
            "workspace_id",
            "provider_type",
            name="uq_provider_configs_workspace_provider",
        ),
        Index("ix_provider_configs_workspace_id_is_active", "workspace_id", "is_active"),
        Index(
            "uq_provider_configs_one_active_per_workspace",
            "workspace_id",
            unique=True,
            postgresql_where=text("is_active = true"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
    )
    provider_type: Mapped[str] = mapped_column(String(32), nullable=False)
    default_model: Mapped[str] = mapped_column(String(120), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    workspace: Mapped[Workspace] = relationship(back_populates="provider_configs")


class Policy(Base):
    """Deterministic inspection and enforcement rules per workspace."""

    __tablename__ = "policies"
    __table_args__ = (
        CheckConstraint(
            "pii_action IN ('allow', 'redact', 'block')",
            name="pii_action_valid",
        ),
        CheckConstraint(
            "credential_action IN ('block', 'redact')",
            name="credential_action_valid",
        ),
        CheckConstraint(
            "injection_action IN ('allow', 'block')",
            name="injection_action_valid",
        ),
        CheckConstraint(
            "injection_threshold >= 0.0 AND injection_threshold <= 1.0",
            name="injection_threshold_range",
        ),
        UniqueConstraint("workspace_id", "name", name="uq_policies_workspace_name"),
        Index("ix_policies_workspace_enabled_priority", "workspace_id", "is_enabled", "priority"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    priority: Mapped[int] = mapped_column(
        Integer, nullable=False, default=100, server_default=text("100")
    )
    detect_pii: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    pii_action: Mapped[str] = mapped_column(
        String(16), nullable=False, default="redact", server_default=text("'redact'")
    )
    detect_credentials: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    credential_action: Mapped[str] = mapped_column(
        String(16), nullable=False, default="block", server_default=text("'block'")
    )
    detect_injection: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    injection_threshold: Mapped[float] = mapped_column(
        Double, nullable=False, default=0.50, server_default=text("0.50")
    )
    injection_action: Mapped[str] = mapped_column(
        String(16), nullable=False, default="block", server_default=text("'block'")
    )
    inspect_response: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    custom_patterns: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    workspace: Mapped[Workspace] = relationship(back_populates="policies")


class SecurityEvent(Base):
    """Sanitized metadata-only audit record for gateway and playground runs."""

    __tablename__ = "security_events"
    __table_args__ = (
        UniqueConstraint("workspace_id", "request_number", name="uq_event_workspace_number"),
        CheckConstraint(
            "source IN ('gateway', 'playground')",
            name="source_valid",
        ),
        CheckConstraint(
            "provider_type IN ('mock', 'groq')",
            name="provider_type_valid",
        ),
        CheckConstraint(
            "decision IN ('allow', 'redact', 'block', 'error')",
            name="decision_valid",
        ),
        CheckConstraint(
            "prompt_char_count >= 0",
            name="prompt_char_count_non_negative",
        ),
        CheckConstraint(
            "response_char_count IS NULL OR response_char_count >= 0",
            name="response_char_count_non_negative",
        ),
        CheckConstraint(
            "injection_score IS NULL OR (injection_score >= 0.0 AND injection_score <= 1.0)",
            name="injection_score_range",
        ),
        CheckConstraint(
            "latency_ms >= 0",
            name="latency_ms_non_negative",
        ),
        Index(
            "ix_security_events_workspace_created_at",
            "workspace_id",
            text("created_at DESC"),
        ),
        Index(
            "ix_security_events_workspace_decision_created_at",
            "workspace_id",
            "decision",
            text("created_at DESC"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
    )
    request_number: Mapped[int] = mapped_column(BigInteger, server_default=FetchedValue())
    api_key_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("api_keys.id", ondelete="SET NULL"),
        nullable=True,
    )
    policy_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("policies.id", ondelete="SET NULL"),
        nullable=True,
    )
    matched_policy_ids: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    provider_type: Mapped[str] = mapped_column(String(32), nullable=False)
    model: Mapped[str] = mapped_column(String(120), nullable=False)
    decision: Mapped[str] = mapped_column(String(16), nullable=False)
    prompt_char_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    response_char_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    injection_score: Mapped[float | None] = mapped_column(Double, nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    stage_timings: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    workspace: Mapped[Workspace] = relationship(back_populates="security_events")
    findings: Mapped[list[DetectionFinding]] = relationship(
        back_populates="event", cascade="all, delete-orphan"
    )


class DetectionFinding(Base):
    """Normalized metadata finding linked to a security event (no matched secret values)."""

    __tablename__ = "detection_findings"
    __table_args__ = (
        CheckConstraint(
            "stage IN ('request_pii', 'request_credential', 'request_injection', 'response_inspection')",
            name="stage_valid",
        ),
        CheckConstraint(
            "severity IN ('low', 'medium', 'high', 'critical')",
            name="severity_valid",
        ),
        CheckConstraint(
            "action_taken IN ('flagged', 'redacted', 'blocked')",
            name="action_taken_valid",
        ),
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0.0 AND confidence <= 1.0)",
            name="confidence_range",
        ),
        CheckConstraint(
            "match_count >= 1",
            name="match_count_positive",
        ),
        Index("ix_detection_findings_workspace_id_event_id", "workspace_id", "event_id"),
        Index(
            "ix_detection_findings_workspace_category_event_id",
            "workspace_id",
            "category",
            "event_id",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("security_events.id", ondelete="CASCADE"),
        nullable=False,
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
    )
    stage: Mapped[str] = mapped_column(String(32), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    action_taken: Mapped[str] = mapped_column(String(16), nullable=False)
    confidence: Mapped[float | None] = mapped_column(Double, nullable=True)
    match_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    event: Mapped[SecurityEvent] = relationship(back_populates="findings")
