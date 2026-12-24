"""Workspace-scoped routing and chat completion assembly."""

import asyncio
from time import time
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ProviderConfig
from app.gateway.schemas import ChatCompletionRequest, ChatCompletionResponse
from app.providers.base import LLMProvider
from app.providers.errors import (
    InvalidProviderResponse,
    ProviderError,
    ProviderTimeout,
    ProviderUnavailable,
)
from app.providers.mock import MockProvider


def resolve_provider(session: Session, workspace_id: UUID, model: str) -> LLMProvider:
    config = session.scalar(
        select(ProviderConfig).where(
            ProviderConfig.workspace_id == workspace_id,
            ProviderConfig.is_active.is_(True),
        )
    )
    # External providers stay disabled until security enforcement is in place.
    if config is None or config.provider_type != "mock" or config.default_model != model:
        raise ProviderUnavailable
    return MockProvider()


async def complete_chat(
    provider: LLMProvider, request: ChatCompletionRequest, timeout_seconds: float
) -> ChatCompletionResponse:
    try:
        # One attempt. asyncio.timeout only converts its own cancellation to TimeoutError.
        async with asyncio.timeout(timeout_seconds):
            choice = await provider.complete(request)
        response = ChatCompletionResponse(
            id=f"chatcmpl-{uuid4().hex}",
            created=int(time()),
            model=request.model,
            choices=[choice],
        )
        if response.choices[0].index != 0:
            raise InvalidProviderResponse
        # Python strings can contain lone surrogates that fail during HTTP serialization.
        response.choices[0].message.content.encode("utf-8")
        return response
    except ProviderError:
        raise
    except TimeoutError:
        raise ProviderTimeout from None
    except ConnectionError:
        raise ProviderUnavailable from None
    except (ValidationError, UnicodeError):
        raise InvalidProviderResponse from None
    except Exception:
        raise ProviderError from None
