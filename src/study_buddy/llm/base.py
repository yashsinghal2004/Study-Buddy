"""Provider-agnostic LLM contract."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from pydantic import BaseModel


@dataclass(frozen=True)
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass(frozen=True)
class LLMResult[T: BaseModel]:
    parsed: T
    usage: Usage
    latency_s: float
    model: str


class LLMClient(Protocol):
    """Anything that can turn (system, user) into a validated pydantic object."""

    model: str

    async def generate_structured[S: BaseModel](
        self, *, system: str, user: str, schema: type[S]
    ) -> LLMResult[S]: ...
