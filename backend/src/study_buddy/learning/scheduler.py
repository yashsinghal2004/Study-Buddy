"""Scheduler facade so the service layer is independent of SM-2 vs FSRS."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from study_buddy.learning import fsrs, sm2
from study_buddy.learning.state import ReviewState

SchedulerKind = Literal["fsrs", "sm2"]


def review(
    kind: SchedulerKind,
    state: ReviewState,
    percentage: float,
    now: datetime,
    *,
    retention: float = 0.9,
) -> tuple[ReviewState, datetime]:
    """Apply one quiz result (0-100) and return (new state, next review time)."""
    if kind == "sm2":
        new = sm2.update(state, sm2.quality_from_percentage(percentage))
        return new, sm2.next_review(new, now)
    new = fsrs.update(state, fsrs.grade_from_percentage(percentage), now, retention)
    return new, fsrs.next_review(new, now)
