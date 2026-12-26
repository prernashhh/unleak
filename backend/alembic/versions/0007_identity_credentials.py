"""Separate sign-in identities and password credentials from user profiles."""

import sqlalchemy as sa
from alembic import op

revision = "b7c1e4a90d52"
down_revision = "ae0520a718b3"


def upgrade() -> None:
    # No user may appear between the backfill and commit.
    op.execute("LOCK TABLE users IN SHARE ROW EXCLUSIVE MODE")
    op.create_table(
        "user_identities",
        sa.Column("id", sa.UUID(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("user_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.String(16), nullable=False),
        sa.Column("issuer", sa.String(64), nullable=False),
        sa.Column("subject", sa.String(255), nullable=False),
        sa.Column("linked_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("issuer", "subject"),
        sa.UniqueConstraint("user_id", "provider"),
        sa.CheckConstraint(
            "provider = 'google' AND issuer = 'https://accounts.google.com' AND btrim(subject) <> ''",
            name="google",
        ),
    )
    op.execute(
        "INSERT INTO user_identities (user_id, provider, issuer, subject, linked_at) "
        "SELECT id, 'google', issuer, subject, created_at FROM users"
    )
    op.alter_column("users", "issuer", nullable=True)
    op.alter_column("users", "subject", nullable=True)
    op.create_check_constraint("identity_pair", "users", "(issuer IS NULL) = (subject IS NULL)")
    op.create_table(
        "password_credentials",
        sa.Column("user_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("login_email", sa.String(320), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("login_email = lower(login_email)", name="normalized"),
        sa.CheckConstraint("password_hash LIKE '$argon2id$%'", name="argon2id"),
    )


def downgrade() -> None:
    op.execute("LOCK TABLE users IN SHARE ROW EXCLUSIVE MODE")
    blocked = op.get_bind().scalar(sa.text(
        "SELECT EXISTS (SELECT 1 FROM users WHERE issuer IS NULL) "
        "OR EXISTS (SELECT 1 FROM password_credentials)"
    ))
    if blocked:
        raise RuntimeError("Downgrade refused: password accounts exist and would be lost")
    op.drop_table("password_credentials")
    op.drop_constraint("identity_pair", "users", type_="check")
    op.alter_column("users", "subject", nullable=False)
    op.alter_column("users", "issuer", nullable=False)
    op.drop_table("user_identities")
