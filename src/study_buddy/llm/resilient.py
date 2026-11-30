"""Retry + metrics wrapper around any LLMClient."""

from __future__ import annotations

import logging

from pydantic import BaseModel
from tenacity import AsyncRetrying, retry_if_exception_type, stop_after_attempt, wait_exponential

from study_buddy.exceptions import LLMError
from study_buddy.llm.base import LLMClient, LLMResult
from study_buddy.observability import metrics

log = logging.getLogger(__name__)


class ResilientLLM:
    def __init__(self, inner: LLMClient, *, max_attempts: int = 3, wait_s: float = 1.0) -> None:
        self._inner = inner
        self._max_attempts = max_attempts
        self._wait_s = wait_s
        self.model = inner.model

    async def generate_structured[S: BaseModel](
        self, *, system: str, user: str, schema: type[S]
    ) -> LLMResult[S]:
        retrying = AsyncRetrying(
            stop=stop_after_attempt(self._max_attempts),
            wait=wait_exponential(multiplier=self._wait_s, max=10),
            retry=retry_if_exception_type(LLMError),
            reraise=True,
        )
        async for attempt in retrying:
            with attempt:
                try:
                    result = await self._inner.generate_structured(
                        system=system, user=user, schema=schema
                    )
                except LLMError as exc:
                    metrics.LLM_CALLS.labels(self.model, "error").inc()
                    log.warning(
                        "llm call failed",
                        extra={"attempt": attempt.retry_state.attempt_number, "error": str(exc)},
                    )
                    raise

        metrics.LLM_CALLS.labels(self.model, "ok").inc()
        metrics.LLM_LATENCY.labels(self.model).observe(result.latency_s)
        metrics.LLM_TOKENS.labels(self.model, "input").inc(result.usage.input_tokens)
        metrics.LLM_TOKENS.labels(self.model, "output").inc(result.usage.output_tokens)
        return result
