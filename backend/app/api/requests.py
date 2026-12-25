"""Read-only local console endpoints for Overview and Requests."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from sqlalchemy.orm import Session

from app.api.auth import require_local_console_workspace
from app.api.errors import GatewayError
from app.audit import queries
from app.db.session import get_db_session
from app.gateway.schemas import ErrorDetail


def _invalid_parameters() -> GatewayError:
    return GatewayError(422, ErrorDetail(
        type="invalid_request_error", code="invalid_parameters", message="Invalid request parameters."
    ))


class ConsoleReadRoute(APIRoute):
    """Prevent FastAPI validation errors from echoing arbitrary filter values."""

    def get_route_handler(self):
        handler = super().get_route_handler()

        async def sanitized(request: Request):
            try:
                return await handler(request)
            except RequestValidationError:
                raise _invalid_parameters() from None

        return sanitized


router = APIRouter(prefix="/api/v1", tags=["audit"], route_class=ConsoleReadRoute)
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
        raise _invalid_parameters()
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
