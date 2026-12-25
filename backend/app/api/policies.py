"""Local-only workspace-scoped policy CRUD endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.api.auth import require_local_console_workspace
from app.api.errors import ConsoleValidationRoute, GatewayError
from app.db.session import get_db_session
from app.gateway.schemas import ErrorDetail, ErrorResponse
from app.policies.configuration import (
    PolicyConflictError,
    PolicyNotFoundError,
    UnusablePolicySetError,
    create_workspace_policy,
    delete_workspace_policy,
    get_policy,
    list_policies,
    update_workspace_policy,
)
from app.policies.schemas import PolicyConfig, PolicyUpdate, StoredPolicy

router = APIRouter(prefix="/api/v1/policies", tags=["policies"], route_class=ConsoleValidationRoute)


def _not_found() -> GatewayError:
    return GatewayError(
        404,
        ErrorDetail(
            type="invalid_request_error",
            code="policy_not_found",
            message="Policy not found.",
        ),
    )


def _conflict() -> GatewayError:
    return GatewayError(
        409,
        ErrorDetail(
            type="policy_error",
            code="policy_conflict",
            message="Policy change conflicts with the workspace configuration.",
        ),
    )


@router.post(
    "",
    status_code=201,
    response_model=StoredPolicy,
    responses={status: {"model": ErrorResponse} for status in (403, 409, 503)},
)
async def create_policy_endpoint(
    body: PolicyConfig,
    workspace_id: UUID = Depends(require_local_console_workspace),
    session: Session = Depends(get_db_session),
) -> StoredPolicy:
    try:
        return await run_in_threadpool(create_workspace_policy, session, workspace_id, body)
    except PolicyConflictError:
        raise _conflict() from None


@router.get(
    "",
    response_model=list[StoredPolicy],
    responses={status: {"model": ErrorResponse} for status in (403, 503)},
)
async def list_policies_endpoint(
    enabled_only: bool = Query(default=False),
    workspace_id: UUID = Depends(require_local_console_workspace),
    session: Session = Depends(get_db_session),
) -> list[StoredPolicy]:
    return await run_in_threadpool(list_policies, session, workspace_id, enabled_only=enabled_only)


@router.get(
    "/{policy_id}",
    response_model=StoredPolicy,
    responses={status: {"model": ErrorResponse} for status in (403, 404, 503)},
)
async def get_policy_endpoint(
    policy_id: UUID,
    workspace_id: UUID = Depends(require_local_console_workspace),
    session: Session = Depends(get_db_session),
) -> StoredPolicy:
    policy = await run_in_threadpool(get_policy, session, workspace_id, policy_id)
    if policy is None:
        raise _not_found()
    return policy


@router.put(
    "/{policy_id}",
    response_model=StoredPolicy,
    responses={status: {"model": ErrorResponse} for status in (403, 404, 409, 503)},
)
async def replace_policy_endpoint(
    policy_id: UUID,
    body: PolicyConfig,
    workspace_id: UUID = Depends(require_local_console_workspace),
    session: Session = Depends(get_db_session),
) -> StoredPolicy:
    try:
        return await run_in_threadpool(update_workspace_policy, session, workspace_id, policy_id, body)
    except PolicyNotFoundError:
        raise _not_found() from None
    except (PolicyConflictError, UnusablePolicySetError):
        raise _conflict() from None


@router.patch(
    "/{policy_id}",
    response_model=StoredPolicy,
    responses={status: {"model": ErrorResponse} for status in (403, 404, 409, 503)},
)
async def patch_policy_endpoint(
    policy_id: UUID,
    body: PolicyUpdate,
    workspace_id: UUID = Depends(require_local_console_workspace),
    session: Session = Depends(get_db_session),
) -> StoredPolicy:
    try:
        return await run_in_threadpool(update_workspace_policy, session, workspace_id, policy_id, body)
    except PolicyNotFoundError:
        raise _not_found() from None
    except (PolicyConflictError, UnusablePolicySetError):
        raise _conflict() from None


@router.delete(
    "/{policy_id}",
    status_code=204,
    responses={status: {"model": ErrorResponse} for status in (403, 404, 409, 503)},
)
async def delete_policy_endpoint(
    policy_id: UUID,
    workspace_id: UUID = Depends(require_local_console_workspace),
    session: Session = Depends(get_db_session),
) -> Response:
    try:
        await run_in_threadpool(delete_workspace_policy, session, workspace_id, policy_id)
    except PolicyNotFoundError:
        raise _not_found() from None
    except UnusablePolicySetError:
        raise _conflict() from None
    return Response(status_code=204)
