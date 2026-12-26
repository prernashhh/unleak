"""Revoke all sessions when a user is disabled, including direct operator updates."""

from alembic import op

revision = "af82d0413ac6"
down_revision = "f2148c5b7d03"


def upgrade() -> None:
    op.execute("""
        CREATE FUNCTION revoke_disabled_sessions() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            UPDATE console_sessions SET revoked_at = greatest(clock_timestamp(), issued_at)
            WHERE user_id = NEW.id AND revoked_at IS NULL;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER revoke_disabled_sessions AFTER UPDATE OF is_active ON users
        FOR EACH ROW WHEN (OLD.is_active AND NOT NEW.is_active)
        EXECUTE FUNCTION revoke_disabled_sessions()
    """)
    op.execute("""
        UPDATE console_sessions SET revoked_at = greatest(clock_timestamp(), issued_at)
        WHERE revoked_at IS NULL AND user_id IN (SELECT id FROM users WHERE NOT is_active)
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER revoke_disabled_sessions ON users")
    op.execute("DROP FUNCTION revoke_disabled_sessions()")
