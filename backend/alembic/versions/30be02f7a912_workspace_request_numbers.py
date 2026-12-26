"""Assign stable request numbers on the first audit insert only."""

from alembic import op
import sqlalchemy as sa

revision = "30be02f7a912"
down_revision = "d1f50d78ab02"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("workspaces", sa.Column("last_request_number", sa.BigInteger(),
                                          nullable=False, server_default=sa.text("0")))
    op.add_column("security_events", sa.Column("request_number", sa.BigInteger()))
    # Only the historical backfill uses chronological order. Numbers are never recomputed.
    op.execute("""
        WITH history AS (
            SELECT id, row_number() OVER (PARTITION BY workspace_id ORDER BY created_at, id) AS n
            FROM security_events
        )
        UPDATE security_events AS event SET request_number = history.n
        FROM history WHERE event.id = history.id
    """)
    op.execute("""
        UPDATE workspaces AS w SET last_request_number = history.last_number
        FROM (SELECT workspace_id, max(request_number) AS last_number
              FROM security_events GROUP BY workspace_id) AS history
        WHERE w.id = history.workspace_id
    """)
    op.alter_column("security_events", "request_number", nullable=False)
    op.create_unique_constraint("uq_event_workspace_number", "security_events",
                                ["workspace_id", "request_number"])
    op.execute("""
        CREATE FUNCTION assign_request_number() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            UPDATE workspaces SET last_request_number = last_request_number + 1
            WHERE id = NEW.workspace_id
            RETURNING last_request_number INTO NEW.request_number;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER number_security_event BEFORE INSERT ON security_events
        FOR EACH ROW EXECUTE FUNCTION assign_request_number()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER number_security_event ON security_events")
    op.execute("DROP FUNCTION assign_request_number()")
    op.drop_constraint("uq_event_workspace_number", "security_events", type_="unique")
    op.drop_column("security_events", "request_number")
    op.drop_column("workspaces", "last_request_number")
