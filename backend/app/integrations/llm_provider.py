"""Replaceable LLM provider protocol and response/error types."""

from __future__ import annotations

from typing import ClassVar, Generic, Protocol, TypeVar

from pydantic import BaseModel

SchemaT = TypeVar("SchemaT", bound=BaseModel)


class AIProviderError(RuntimeError):
    """Base error for AI provider failures."""


class AIProviderUnavailableError(AIProviderError):
    """Raised when the AI provider is unconfigured, timed out, or unreachable."""


class AIResponseValidationError(AIProviderError):
    """Raised when the AI provider returns malformed or schema-invalid output."""


class StructuredLLMResponse(BaseModel, Generic[SchemaT]):
    """Validated structured response returned by an ``LLMProvider``."""

    parsed: SchemaT
    raw_text: str
    model: str
    tokens_in: int = 0
    tokens_out: int = 0
    estimated_cost_usd: float = 0.0
    latency_ms: float = 0.0


class LLMProvider(Protocol):
    """Contract implemented by replaceable semantic AI providers."""

    name: ClassVar[str]

    def is_available(self) -> bool:
        """Return True when the provider is configured and ready."""
        ...

    def complete_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[SchemaT],
        temperature: float = 0.0,
    ) -> StructuredLLMResponse[SchemaT]:
        """Generate and validate output conforming to ``response_schema``."""
        ...
