"""Idempotent local default workspace seed for Sieve."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db.models import Policy, ProviderConfig, Workspace
from app.db.session import create_engine_from_settings, create_session_factory
from app.policies.configuration import create_policy
from app.policies.schemas import PolicyConfig

DEFAULT_POLICY_NAME = "default-baseline"


@dataclass(frozen=True)
class SeedResult:
    """Summary of objects ensured by the seed operation."""

    workspace: Workspace
    provider_config: ProviderConfig
    default_policy: Policy
    created_workspace: bool
    created_provider_config: bool
    created_policy: bool


def seed_default_workspace(
    session: Session,
    settings: Settings | None = None,
) -> SeedResult:
    """Ensure the single local default workspace, provider config, and baseline policy exist."""
    resolved = settings or get_settings()

    workspace = session.scalar(
        select(Workspace).where(Workspace.slug == resolved.default_workspace_slug)
    )
    created_workspace = False
    if workspace is None:
        workspace = Workspace(
            name=resolved.default_workspace_name,
            slug=resolved.default_workspace_slug,
        )
        session.add(workspace)
        session.flush()
        created_workspace = True

    provider_config = session.scalar(
        select(ProviderConfig).where(
            ProviderConfig.workspace_id == workspace.id,
            ProviderConfig.provider_type == resolved.default_provider,
        )
    )
    created_provider_config = False
    if provider_config is None:
        has_active_provider = (
            session.scalar(
                select(ProviderConfig.id).where(
                    ProviderConfig.workspace_id == workspace.id,
                    ProviderConfig.is_active.is_(True),
                )
            )
            is not None
        )
        provider_config = ProviderConfig(
            workspace_id=workspace.id,
            provider_type=resolved.default_provider,
            default_model=resolved.default_model,
            is_active=not has_active_provider,
        )
        session.add(provider_config)
        session.flush()
        created_provider_config = True

    default_policy = session.scalar(
        select(Policy).where(
            Policy.workspace_id == workspace.id,
            Policy.name == DEFAULT_POLICY_NAME,
        )
    )
    created_policy = False
    if default_policy is None:
        default_policy = create_policy(
            session, workspace.id,
            PolicyConfig(
                name=DEFAULT_POLICY_NAME,
                description="Baseline local guardrails for PII redaction, credential blocking, and injection screening.",
            ),
        )
        created_policy = True

    return SeedResult(
        workspace=workspace,
        provider_config=provider_config,
        default_policy=default_policy,
        created_workspace=created_workspace,
        created_provider_config=created_provider_config,
        created_policy=created_policy,
    )


def main() -> None:
    """CLI entrypoint for idempotent local workspace seeding."""
    settings = get_settings()
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)
    try:
        with session_factory() as session:
            result = seed_default_workspace(session, settings)
            session.commit()
            print(
                f"Seeded workspace={result.workspace.slug} "
                f"(created_workspace={result.created_workspace}, "
                f"created_provider_config={result.created_provider_config}, "
                f"created_policy={result.created_policy})"
            )
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
