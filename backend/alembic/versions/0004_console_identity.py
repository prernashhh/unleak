"""Google identity and member session storage."""

import sqlalchemy as sa
from alembic import op

revision = "f2148c5b7d03"
down_revision = "30be02f7a912"


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("issuer", sa.String(64), nullable=False),
        sa.Column("subject", sa.String(255), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("is_active", sa.Boolean, server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("issuer", "subject"),
        sa.CheckConstraint("issuer = 'https://accounts.google.com'", name="google"),
        sa.CheckConstraint("btrim(subject) <> '' AND btrim(email) <> ''", name="identity"),
    )
    op.create_table(
        "workspace_members",
        sa.Column("workspace_id", sa.UUID(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("user_id", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("joined_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Index("ix_workspace_members_user_id", "user_id"),
        sa.CheckConstraint("role IN ('owner', 'editor', 'viewer')", name="role"),
    )
    op.create_table(
        "oauth_attempts",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("state_digest", sa.LargeBinary, unique=True, nullable=False),
        sa.Column("nonce_digest", sa.LargeBinary, nullable=False),
        sa.Column("binding_digest", sa.LargeBinary, nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True)),
        sa.Index("ix_oauth_attempts_expires_at", "expires_at"),
        sa.CheckConstraint("expires_at > issued_at AND expires_at <= issued_at + interval '5 minutes'", name="expiry"),
        sa.CheckConstraint("consumed_at >= issued_at AND consumed_at < expires_at", name="consumed"),
        sa.CheckConstraint("octet_length(state_digest) = 32", name="state_digest"),
        sa.CheckConstraint("octet_length(nonce_digest) = 32", name="nonce_digest"),
        sa.CheckConstraint("octet_length(binding_digest) = 32", name="binding_digest"),
    )
    op.create_table(
        "console_sessions",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("workspace_id", sa.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.UUID(as_uuid=True), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("token_digest", sa.LargeBinary, unique=True, nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("idle_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("absolute_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(["workspace_id", "user_id"], ["workspace_members.workspace_id", "workspace_members.user_id"], ondelete="CASCADE"),
        sa.Index("ix_console_sessions_user_id", "user_id"),
        sa.Index("ix_console_sessions_idle_expires_at", "idle_expires_at"),
        sa.CheckConstraint("kind = 'member'", name="member"),
        sa.CheckConstraint("issued_at <= last_seen_at AND last_seen_at < idle_expires_at AND idle_expires_at <= absolute_expires_at", name="lifetime"),
        sa.CheckConstraint("idle_expires_at <= last_seen_at + interval '30 minutes'", name="idle"),
        sa.CheckConstraint("absolute_expires_at <= issued_at + interval '12 hours'", name="absolute"),
        sa.CheckConstraint("revoked_at >= issued_at", name="revoked"),
        sa.CheckConstraint("octet_length(token_digest) = 32", name="token_digest"),
    )


def downgrade() -> None:
    op.drop_table("console_sessions")
    op.drop_table("oauth_attempts")
    op.drop_table("workspace_members")
    op.drop_table("users")
