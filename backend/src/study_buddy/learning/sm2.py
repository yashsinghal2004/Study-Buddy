"""SM-2 spaced-repetition scheduling, applied per topic."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta

from study_buddy.learning.state import ReviewState

__all__ = ["ReviewState", "next_review", "quality_from_percentage", "update"]


def quality_from_percentage(percentage: float) -> int:
    """Map a 0-100 quiz score onto SM-2's 0-5 recall-quality scale."""
    return max(0, min(5, round(percentage / 20)))


def update(state: ReviewState, quality: int) -> ReviewState:
    if not 0 <= quality <= 5:
        raise ValueError("quality must be in 0..5")
    ease = max(1.3, state.ease_factor + 0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02))
    if quality < 3:
        return replace(state, repetitions=0, ease_factor=ease, interval_days=1)
    if state.repetitions == 0:
        interval = 1
    elif state.repetitions == 1:
        interval = 6
    else:
        interval = round(state.interval_days * state.ease_factor)
    return replace(
        state, repetitions=state.repetitions + 1, ease_factor=ease, interval_days=interval
    )


def next_review(state: ReviewState, now: datetime) -> datetime:
    return now + timedelta(days=state.interval_days)
