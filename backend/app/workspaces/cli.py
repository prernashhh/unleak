"""Local gateway key management."""

import argparse
import sys
from uuid import UUID

from sqlalchemy import select

from app.config import get_settings
from app.db.models import Workspace
from app.db.session import create_engine_from_settings, create_session_factory
from app.workspaces.keys import create_key, revoke_key


def main() -> None:
    settings = get_settings()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", default=settings.default_workspace_slug, metavar="SLUG")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("create").add_argument("name")
    commands.add_parser("revoke").add_argument("key_id", type=UUID)
    args = parser.parse_args()
    engine = create_engine_from_settings(settings)
    try:
        with create_session_factory(engine).begin() as session:
            workspace_id = session.scalar(select(Workspace.id).where(Workspace.slug == args.workspace))
            if workspace_id is None:
                parser.error("Workspace not found")
            if args.command == "create":
                if not 1 <= len(args.name.strip()) <= 120:
                    parser.error("Key name must contain 1 to 120 characters")
                pepper = settings.gateway_key_pepper.get_secret_value()
                try:
                    key_id, token = create_key(session, workspace_id, args.name.strip(), pepper)
                except ValueError as exc:
                    parser.error(str(exc))
            elif not revoke_key(session, workspace_id, args.key_id):
                parser.error("Key not found or already revoked")
    finally:
        engine.dispose()

    if args.command == "create":
        print(f"Key ID: {key_id}", file=sys.stderr)
        print(token)  # One-time disclosure only after successful commit.


if __name__ == "__main__":
    main()
