from __future__ import annotations

from study_buddy.config import Settings
from study_buddy.llm.base import LLMClient
from study_buddy.llm.resilient import ResilientLLM


def build_llm(settings: Settings) -> LLMClient:
    if settings.llm_provider == "fake":
        from study_buddy.llm.fake import FakeLLM

        inner: LLMClient = FakeLLM()
    else:
        from study_buddy.llm.groq import GroqLLM

        inner = GroqLLM(settings)
    return ResilientLLM(
        inner, max_attempts=settings.llm_max_attempts, wait_s=settings.llm_retry_wait_s
    )
