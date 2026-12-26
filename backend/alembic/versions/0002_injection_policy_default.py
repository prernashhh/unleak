"""Align new policies and untouched default seeds with Horizon's cutoff."""

from alembic import op
import sqlalchemy as sa

revision = "d1f50d78ab02"
down_revision = "35ce4f327ec7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("policies", "injection_threshold", server_default=sa.text("0.50"))
    op.execute("""
        UPDATE policies SET injection_threshold = 0.50, updated_at = now()
        WHERE name = 'default-baseline'
          AND description = 'Baseline local guardrails for PII redaction, credential blocking, and injection screening.'
          AND injection_threshold = 0.75 AND created_at = updated_at
          AND is_enabled AND priority = 100 AND inspect_response
          AND detect_injection AND injection_action = 'block'
          AND detect_credentials AND credential_action = 'block'
          AND detect_pii AND pii_action = 'redact' AND custom_patterns = '[]'::jsonb
    """)


def downgrade() -> None:
    # Existing 0.50 values cannot safely be distinguished from user selections.
    op.alter_column("policies", "injection_threshold", server_default=sa.text("0.75"))
