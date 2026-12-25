"""Read-only local console endpoints for Overview and Requests."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.auth import require_local_console_workspace
from app.api.errors import ConsoleValidationRoute, GatewayError, invalid_parameters
from app.audit import queries
from app.db.session import get_db_session
from app.gateway.schemas import ErrorDetail


router = APIRouter(prefix="/api/v1", tags=["audit"], route_class=ConsoleValidationRoute)
WorkspaceId = Annotated[UUID, Depends(require_local_console_workspace)]
Database = Annotated[Session, Depends(get_db_session)]


@router.get("/overview")
def overview(workspace_id: WorkspaceId, session: Database) -> queries.Overview:
    return queries.overview(session, workspace_id)


@router.get("/events", include_in_schema=False)
@router.get("/requests")
def requests(
    workspace_id: WorkspaceId, session: Database, filters: Annotated[queries.RequestFilters, Query()]
) -> queries.RequestPage:
    if filters.start and filters.end and filters.start >= filters.end:
        raise invalid_parameters()
    return queries.list_requests(session, workspace_id, filters)


@router.get("/events/{request_id}", include_in_schema=False)
@router.get("/requests/{request_id}")
def request_detail(request_id: UUID, workspace_id: WorkspaceId, session: Database) -> queries.RequestDetail:
    detail = queries.request_detail(session, workspace_id, request_id)
    if detail is None:
        raise GatewayError(404, ErrorDetail(
            type="invalid_request_error", code="request_not_found", message="Request not found."
        ))
    return detail
