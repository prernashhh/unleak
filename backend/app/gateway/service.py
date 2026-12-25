"""Workspace-scoped routing and chat completion assembly."""

import asyncio
from time import time
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.models import ProviderConfig
from app.gateway.schemas import ChatCompletionRequest, ChatCompletionResponse
from app.providers.base import LLMProvider
from app.providers.errors import (
    InvalidProviderResponse,
    ProviderError,
    ProviderTimeout,
    ProviderUnavailable,
)
from app.providers.groq import GroqProvider
from app.providers.mock import MockProvider


def resolve_provider(session: Session, workspace_id: UUID, model: str, settings: Settings) -> LLMProvider:
    config = session.scalar(
        select(ProviderConfig).where(
            ProviderConfig.workspace_id == workspace_id,
            ProviderConfig.is_active.is_(True),
        )
    )
    if config is None or config.default_model != model or config.provider_type != settings.default_provider:
        raise ProviderUnavailable
    if config.provider_type == "mock":
        return MockProvider()
    if config.provider_type == "groq":
        provider = GroqProvider(settings)
        provider.require_configured(model)
        return provider
    raise ProviderUnavailable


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
