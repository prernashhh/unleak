"""Persistent rate-limit counters and unverified password signups."""

import sqlalchemy as sa
from alembic import op

revision = "c4a8f2e61b37"
down_revision = "b7c1e4a90d52"


def upgrade() -> None:
    op.create_table(
        "rate_limits",
        sa.Column("scope", sa.String(32), primary_key=True),
        sa.Column("bucket_digest", sa.LargeBinary(), primary_key=True),
        sa.Column("window_start", sa.DateTime(timezone=True), primary_key=True),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("octet_length(bucket_digest) = 32", name="bucket_digest"),
        sa.CheckConstraint("count > 0 AND expires_at > window_start", name="window"),
    )
    op.create_index("ix_rate_limits_expires_at", "rate_limits", ["expires_at"])
    op.create_table(
        "pending_registrations",
        sa.Column("id", sa.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("token_digest", sa.LargeBinary(), nullable=False, unique=True),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("email = lower(email)", name="normalized"),
        sa.CheckConstraint("password_hash LIKE '$argon2id$%'", name="argon2id"),
        sa.CheckConstraint("octet_length(token_digest) = 32", name="token_digest"),
        sa.CheckConstraint(
            "expires_at > issued_at AND expires_at <= issued_at + interval '24 hours'", name="expiry",
        ),
    )
    op.create_index("ix_pending_registrations_email", "pending_registrations", ["email"])
    op.create_index("ix_pending_registrations_expires_at", "pending_registrations", ["expires_at"])


def downgrade() -> None:
    # Both tables hold only short-lived state.
    op.drop_table("pending_registrations")
    op.drop_table("rate_limits")
