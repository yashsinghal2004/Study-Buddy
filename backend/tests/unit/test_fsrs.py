from datetime import UTC, datetime, timedelta

import pytest

from study_buddy.learning import fsrs, scheduler
from study_buddy.learning.state import ReviewState

T0 = datetime(2026, 1, 1, tzinfo=UTC)


def test_grade_mapping() -> None:
    pcts = (0, 49, 50, 69, 70, 89, 90, 100)
    assert [fsrs.grade_from_percentage(p) for p in pcts] == [1, 1, 2, 2, 3, 3, 4, 4]


def test_first_review_uses_initial_stability_and_schedules_it() -> None:
    again = fsrs.update(ReviewState(), fsrs.AGAIN, T0)
    easy = fsrs.update(ReviewState(), fsrs.EASY, T0)
    assert again.stability == pytest.approx(fsrs.W[0])
    assert easy.stability == pytest.approx(fsrs.W[3])
    assert easy.interval_days > again.interval_days >= 1
    assert again.lapses == 1 and easy.lapses == 0


def test_interval_equals_stability_at_ninety_percent_retention() -> None:
    assert fsrs.interval_for(10.0, 0.9) == 10
    assert fsrs.interval_for(10.0, 0.97) < 10 < fsrs.interval_for(10.0, 0.8)


def test_stability_grows_on_successful_on_time_reviews() -> None:
    state, now = ReviewState(), T0
    intervals = []
    for _ in range(5):
        state = fsrs.update(state, fsrs.GOOD, now)
        intervals.append(state.interval_days)
        now += timedelta(days=state.interval_days)
    assert intervals == sorted(intervals) and intervals[-1] > intervals[0] * 3


def test_lapse_shrinks_stability_and_resets_streak() -> None:
    good = fsrs.update(ReviewState(), fsrs.GOOD, T0)
    later = T0 + timedelta(days=good.interval_days)
    lapsed = fsrs.update(good, fsrs.AGAIN, later)
    assert lapsed.stability < good.stability
    assert lapsed.lapses == good.lapses + 1 and lapsed.repetitions == 0


def test_hard_grows_less_than_good_less_than_easy() -> None:
    base = fsrs.update(ReviewState(), fsrs.GOOD, T0)
    later = T0 + timedelta(days=base.interval_days)
    s = {g: fsrs.update(base, g, later).stability for g in (fsrs.HARD, fsrs.GOOD, fsrs.EASY)}
    assert s[fsrs.HARD] < s[fsrs.GOOD] < s[fsrs.EASY]


def test_difficulty_moves_with_grades_and_stays_bounded() -> None:
    first = fsrs.update(ReviewState(), fsrs.GOOD, T0)
    state, now = first, T0
    for _ in range(30):
        now += timedelta(days=max(state.interval_days, 1))
        state = fsrs.update(state, fsrs.AGAIN, now)
    assert 1.0 <= state.difficulty <= 10.0
    assert state.difficulty > first.difficulty


def test_reviewing_early_helps_less_than_reviewing_on_time() -> None:
    base = fsrs.update(ReviewState(), fsrs.GOOD, T0)
    early = fsrs.update(base, fsrs.GOOD, T0 + timedelta(hours=2))
    on_time = fsrs.update(base, fsrs.GOOD, T0 + timedelta(days=base.interval_days))
    assert early.stability < on_time.stability


def test_validation() -> None:
    with pytest.raises(ValueError, match="grade"):
        fsrs.update(ReviewState(), 5, T0)
    with pytest.raises(ValueError, match="retention"):
        fsrs.update(ReviewState(), 3, T0, retention=1.0)


def test_scheduler_facade_dispatches_both_algorithms() -> None:
    new_fsrs, due_fsrs = scheduler.review("fsrs", ReviewState(), 95, T0)
    new_sm2, due_sm2 = scheduler.review("sm2", ReviewState(), 95, T0)
    assert new_fsrs.stability > 0 and new_sm2.stability == 0
    assert due_fsrs > T0 and due_sm2 == T0 + timedelta(days=1)
