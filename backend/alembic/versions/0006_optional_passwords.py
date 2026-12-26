"""Allow verified Google members to enroll a separate Unleak password."""

import sqlalchemy as sa
from alembic import op

revision = "ae0520a718b3"
down_revision = "af82d0413ac6"


def upgrade() -> None:
    op.add_column("console_sessions", sa.Column(
        "google_verified_at", sa.DateTime(timezone=True), nullable=True,
    ))
    op.create_table(
        "console_passwords",
        sa.Column("user_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("login_email", sa.String(320), nullable=False, unique=True),
        sa.Column("salt", sa.LargeBinary(), nullable=False),
        sa.Column("scrypt_hash", sa.LargeBinary(), nullable=False),
        sa.CheckConstraint("octet_length(salt) = 16 AND octet_length(scrypt_hash) = 32", name="lengths"),
    )


def downgrade() -> None:
    op.drop_table("console_passwords")
    op.drop_column("console_sessions", "google_verified_at")
