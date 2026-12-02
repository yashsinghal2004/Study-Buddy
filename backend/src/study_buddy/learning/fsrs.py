"""FSRS-4.5 spaced-repetition scheduler (the modern successor to SM-2).

SM-2 uses a single ease factor. FSRS models memory with two latent variables, *stability* (how
many days until recall probability falls to 90%) and *difficulty*, and schedules the next review
for a target retention. The default weights below are the published FSRS-4.5 defaults; they are
not fitted to this application's data, so treat intervals as a sound prior rather than a
personalised optimum.
"""

from __future__ import annotations

import math
from dataclasses import replace
from datetime import datetime, timedelta

from study_buddy.learning.state import ReviewState

W = (
    0.4872, 1.4003, 3.7145, 13.8206, 5.1618, 1.2298, 0.8975, 0.031, 1.6474,
    0.1367, 1.0461, 2.1072, 0.0793, 0.3246, 1.587, 0.2272, 2.8755,
)  # fmt: skip
DECAY = -0.5
FACTOR = 19 / 81
MAX_INTERVAL_DAYS = 36500

AGAIN, HARD, GOOD, EASY = 1, 2, 3, 4


def grade_from_percentage(percentage: float) -> int:
    """Map a 0-100 quiz score onto FSRS's four ratings."""
    if percentage < 50:
        return AGAIN
    if percentage < 70:
        return HARD
    if percentage < 90:
        return GOOD
    return EASY


def retrievability(elapsed_days: float, stability: float) -> float:
    return float((1 + FACTOR * max(elapsed_days, 0.0) / stability) ** DECAY)


def _clamp_d(d: float) -> float:
    return min(max(d, 1.0), 10.0)


def _init_difficulty(grade: int) -> float:
    return _clamp_d(W[4] - W[5] * (grade - 3))


def interval_for(stability: float, retention: float) -> int:
    days = stability / FACTOR * (retention ** (1 / DECAY) - 1)
    return max(1, min(MAX_INTERVAL_DAYS, round(days)))


def update(state: ReviewState, grade: int, now: datetime, retention: float = 0.9) -> ReviewState:
    """Return the new state after a review with `grade` (1..4) at time `now`."""
    if grade not in (AGAIN, HARD, GOOD, EASY):
        raise ValueError("grade must be in 1..4")
    if not 0.5 <= retention < 1.0:
        raise ValueError("retention must be in [0.5, 1.0)")

    if state.stability <= 0 or state.last_review is None:  # first ever review
        stability = W[grade - 1]
        difficulty = _init_difficulty(grade)
        lapses = 1 if grade == AGAIN else 0
    else:
        elapsed = max((now - state.last_review).total_seconds() / 86400, 0.0)
        r = retrievability(elapsed, state.stability)
        d = state.difficulty
        # difficulty: linear step, then mean-reversion toward the "Good" initial difficulty
        d_next = _clamp_d(W[7] * _init_difficulty(GOOD) + (1 - W[7]) * (d - W[6] * (grade - 3)))
        if grade == AGAIN:
            stability = min(
                state.stability,
                W[11]
                * d ** -W[12]
                * ((state.stability + 1) ** W[13] - 1)
                * math.exp(W[14] * (1 - r)),
            )
            lapses = state.lapses + 1
        else:
            hard = W[15] if grade == HARD else 1.0
            easy = W[16] if grade == EASY else 1.0
            stability = state.stability * (
                1
                + math.exp(W[8]) * (11 - d) * state.stability**-W[9]
                * (math.exp(W[10] * (1 - r)) - 1) * hard * easy
            )  # fmt: skip
            lapses = state.lapses
        difficulty = d_next
        stability = max(stability, 0.01)

    interval = interval_for(stability, retention)
    return replace(
        state,
        stability=stability,
        difficulty=difficulty,
        lapses=lapses,
        last_review=now,
        interval_days=interval,
        repetitions=state.repetitions + 1 if grade != AGAIN else 0,
    )


def next_review(state: ReviewState, now: datetime) -> datetime:
    return now + timedelta(days=state.interval_days)
