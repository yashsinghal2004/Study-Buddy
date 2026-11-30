"""Groq implementation (via LangChain) using native structured output."""

from __future__ import annotations

import time
from typing import Any, cast

from pydantic import BaseModel

from study_buddy.config import Settings
from study_buddy.exceptions import ConfigurationError, LLMError
from study_buddy.llm.base import LLMResult, Usage


class GroqLLM:
    def __init__(self, settings: Settings) -> None:
        if settings.groq_api_key is None or not settings.groq_api_key.get_secret_value().strip():
            raise ConfigurationError(
                "GROQ_API_KEY is not set. Set it in .env, or use LLM_PROVIDER=fake for offline use."
            )
        from langchain_groq import ChatGroq

        self.model = settings.llm_model
        self._chat = ChatGroq(  # type: ignore[call-arg]
            api_key=settings.groq_api_key,
            model=settings.llm_model,
            temperature=settings.llm_temperature,
            timeout=settings.llm_timeout_s,
            max_retries=0,  # retries are owned by ResilientLLM so they are observable
        )

    async def generate_structured[S: BaseModel](
        self, *, system: str, user: str, schema: type[S]
    ) -> LLMResult[S]:
        runnable = self._chat.with_structured_output(schema, include_raw=True)
        start = time.perf_counter()
        try:
            out = cast(
                dict[str, Any], await runnable.ainvoke([("system", system), ("human", user)])
            )
        except Exception as exc:
            raise LLMError(f"Groq request failed: {exc}") from exc
        latency = time.perf_counter() - start

        parsed = out.get("parsed")
        if parsed is None:
            raise LLMError(f"Model output did not match schema: {out.get('parsing_error')}")
        meta = getattr(out.get("raw"), "usage_metadata", None) or {}
        usage = Usage(meta.get("input_tokens", 0), meta.get("output_tokens", 0))
        return LLMResult(parsed=parsed, usage=usage, latency_s=latency, model=self.model)
