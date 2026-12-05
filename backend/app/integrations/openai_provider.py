"""OpenAI Structured Outputs provider adapter using unified application Settings."""

from __future__ import annotations

import json
import logging
import random
import re
import time
from collections.abc import Callable
from typing import Any, ClassVar, TypeVar

import openai
from pydantic import BaseModel, ValidationError

from app.core.config import Settings, get_settings
from app.integrations.llm_provider import (
    AIProviderUnavailableError,
    AIResponseValidationError,
    StructuredLLMResponse,
)

log = logging.getLogger(__name__)
SchemaT = TypeVar("SchemaT", bound=BaseModel)

_RETRYABLE_EXC: tuple[type[Exception], ...] = (
    openai.RateLimitError,
    openai.InternalServerError,
    openai.APIConnectionError,
    openai.APITimeoutError,
)


def _enforce_strict_json_schema(node: Any) -> Any:
    """Recursively enforce OpenAI strict JSON Schema rules on all object nodes."""
    if isinstance(node, dict):
        if node.get("type") == "object":
            node["additionalProperties"] = False
            props = node.get("properties")
            if isinstance(props, dict):
                node["required"] = list(props.keys())
        for v in node.values():
            _enforce_strict_json_schema(v)
    elif isinstance(node, list):
        for item in node:
            _enforce_strict_json_schema(item)
    return node


def _strip_json_fences(raw_text: str) -> str:
    """Strip optional markdown JSON fences returned by compatible gateways."""
    text = raw_text.strip()
    m = re.match(r"^```(?:json)?\s*\n?(.*?)\n?```$", text, re.DOTALL | re.IGNORECASE)
    return m.group(1).strip() if m else text


def _estimate_cost(model: str, tokens_in: int, tokens_out: int) -> float:
    # Conservative default pricing estimate (USD per 1M tokens) for gpt-4o-mini class
    in_rate = 0.15 if "mini" in model else 2.50
    out_rate = 0.60 if "mini" in model else 10.00
    return round((tokens_in * in_rate + tokens_out * out_rate) / 1_000_000, 6)


class OpenAIProvider:
    """Replaceable OpenAI implementation of ``LLMProvider``."""

    name: ClassVar[str] = "openai"

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        client: openai.OpenAI | None = None,
        sleep: Callable[[float], None] = time.sleep,
        rand: Callable[[], float] = random.random,
    ) -> None:
        st = settings or get_settings()
        self._api_key = (st.openai_api_key or "").strip()
        self._model = st.openai_model
        self._timeout_s = st.openai_timeout_seconds
        self._max_retries = max(1, st.openai_max_retries)
        self._base_url = (st.openai_base_url or "").strip() or None
        self._sleep = sleep
        self._rand = rand
        self._client = client

    def is_available(self) -> bool:
        return self._client is not None or bool(self._api_key)

    def _get_client(self) -> openai.OpenAI:
        if self._client is not None:
            return self._client
        if not self._api_key:
            raise AIProviderUnavailableError(
                "OPENAI_API_KEY is not configured; using deterministic fallback."
            )
        kwargs: dict[str, Any] = {
            "api_key": self._api_key,
            "timeout": self._timeout_s,
            "max_retries": 0,
        }
        if self._base_url:
            kwargs["base_url"] = self._base_url
        self._client = openai.OpenAI(**kwargs)
        return self._client

    def complete_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[SchemaT],
        temperature: float = 0.0,
    ) -> StructuredLLMResponse[SchemaT]:
        client = self._get_client()
        schema = _enforce_strict_json_schema(response_schema.model_json_schema())
        schema_system = (
            f"{system_prompt}\n\n"
            "OUTPUT FORMAT REQUIREMENT: Respond with ONLY a single valid raw JSON object "
            "(no markdown headings, no code fences, no explanatory prose) conforming strictly "
            f"to this JSON Schema:\n{json.dumps(schema, ensure_ascii=False)}"
        )

        last_exc: Exception | None = None
        completion: Any = None
        t0 = time.perf_counter()

        for attempt in range(self._max_retries):
            try:
                completion = client.chat.completions.create(
                    model=self._model,
                    temperature=temperature,
                    messages=[
                        {"role": "system", "content": schema_system},
                        {"role": "user", "content": user_prompt},
                    ],
                    response_format={
                        "type": "json_schema",
                        "json_schema": {
                            "name": response_schema.__name__,
                            "schema": schema,
                            "strict": True,
                        },
                    },
                )
                break
            except _RETRYABLE_EXC as exc:
                last_exc = exc
                log.warning(
                    "OpenAI transient error (attempt %d/%d): %s",
                    attempt + 1,
                    self._max_retries,
                    type(exc).__name__,
                )
                if attempt >= self._max_retries - 1:
                    raise AIProviderUnavailableError(
                        f"OpenAI request failed after {self._max_retries} attempts: {type(exc).__name__}"
                    ) from exc
                self._sleep(0.5 * (2**attempt) + self._rand() * 0.25)
            except openai.OpenAIError as exc:
                log.warning("OpenAI non-retryable error: %s", type(exc).__name__)
                raise AIProviderUnavailableError(
                    f"OpenAI request failed: {type(exc).__name__}"
                ) from exc

        if completion is None:
            raise AIProviderUnavailableError(f"OpenAI request failed: {type(last_exc).__name__ if last_exc else 'unknown'}")

        latency_ms = round((time.perf_counter() - t0) * 1000, 1)
        try:
            raw_text = completion.choices[0].message.content or ""
            cleaned_text = _strip_json_fences(raw_text)
            if not cleaned_text:
                raise AIResponseValidationError("OpenAI returned empty content.")
            parsed = response_schema.model_validate_json(cleaned_text)
        except (IndexError, AttributeError, ValidationError, ValueError) as exc:
            raise AIResponseValidationError(
                f"Malformed AI structured response: {exc}"
            ) from exc

        usage = getattr(completion, "usage", None)
        tokens_in = int(getattr(usage, "prompt_tokens", 0) or 0)
        tokens_out = int(getattr(usage, "completion_tokens", 0) or 0)
        return StructuredLLMResponse(
            parsed=parsed,
            raw_text=raw_text,
            model=self._model,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            estimated_cost_usd=_estimate_cost(self._model, tokens_in, tokens_out),
            latency_ms=latency_ms,
        )
