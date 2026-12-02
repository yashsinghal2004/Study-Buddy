"""Scheduler-agnostic review state persisted per (user, topic)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class ReviewState:
    # SM-2 fields
    repetitions: int = 0
    ease_factor: float = 2.5
    interval_days: int = 0
    # FSRS fields (stability is in days; difficulty is 1..10)
    stability: float = 0.0
    difficulty: float = 0.0
    lapses: int = 0
    last_review: datetime | None = None
