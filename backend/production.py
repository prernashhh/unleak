"""Restricted production image commands. Never emit connection diagnostics."""
import os
import sys
from http.client import HTTPConnection


def check_database():
    from app.config import get_settings
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    from sqlalchemy import create_engine, text
    from sqlalchemy.pool import NullPool

    expected = ScriptDirectory.from_config(Config("alembic.ini")).get_current_head()
    engine = create_engine(get_settings().database_url, poolclass=NullPool,
                           hide_parameters=True, connect_args={"connect_timeout": 3})
    with engine.connect() as db:
        db.execute(text("SET LOCAL statement_timeout = 3000"))
        if not expected or db.scalars(text("SELECT version_num FROM alembic_version")).all() != [expected]:
            raise RuntimeError("Migration required")


def main(command):
    if os.environ.get("UNLEAK_ENV") != "production" or not os.environ.get("UNLEAK_DATABASE_URL"):
        raise SystemExit("Production environment and database required")
    if command == "probe":
        conn = HTTPConnection("127.0.0.1", 8000, timeout=3)
        try:
            conn.request("GET", "/ready", headers={"Host": "localhost"})
            if conn.getresponse().status != 200:
                raise RuntimeError("Not ready")
        finally:
            conn.close()
        check_database()
        return

    from app.main import app
    if app.state.settings.env != "production":
        raise SystemExit("Production settings required")
    if command == "migrate":
        from alembic import command as migrations
        from alembic.config import Config
        migrations.upgrade(Config("alembic.ini"), "head")
    check_database()
    if command == "serve":
        import uvicorn
        uvicorn.run(app, host="0.0.0.0", port=8000, proxy_headers=False, access_log=False,
                    limit_concurrency=32, timeout_keep_alive=5, timeout_graceful_shutdown=45)
    elif command not in ("migrate", "check"):
        raise SystemExit("Expected serve, check, migrate or probe")


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except Exception:
        raise SystemExit("Production check or startup failed. Check configuration, models and schema.") from None
