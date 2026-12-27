"""Bound chat and Playground load before authentication checks out a connection."""

import asyncio
from collections.abc import AsyncIterator

from fastapi import Request

from app.api.errors import GatewayError
from app.gateway.schemas import ErrorDetail


def _busy() -> GatewayError:
    return GatewayError(503, ErrorDetail(
        type="server_error", code="gateway_busy", message="Inspection capacity unavailable.",
    ))


class InspectionCapacity:
    """Per application event loop. No request bodies or identities in the queue."""

    def __init__(self):
        self.active = asyncio.BoundedSemaphore(4)
        self.admitted = 0

    async def acquire(self) -> None:
        if self.admitted >= 16:
            raise _busy()
        self.admitted += 1
        try:
            async with asyncio.timeout(1):
                await self.active.acquire()
        except TimeoutError:
            self.admitted -= 1
            raise _busy() from None
        except BaseException:
            self.admitted -= 1
            raise

    def release(self) -> None:
        self.active.release()
        self.admitted -= 1


async def inspection_slot(request: Request) -> AsyncIterator[None]:
    capacity = request.app.state.inspection_capacity
    await capacity.acquire()
    try:
        yield
    finally:
        capacity.release()
