from datetime import UTC, datetime

import pytest

from study_buddy.generation import quality
from study_buddy.learning import sm2


def test_duplicate_detection() -> None:
    asked = ["What does the mitochondria produce for the cell?"]
    assert quality.is_duplicate("What does a mitochondria produce for a cell?", asked, 0.8)
    assert not quality.is_duplicate("Explain the TCP three-way handshake", asked, 0.8)


def test_grounding_overlap() -> None:
    ctx = "Chlorophyll absorbs sunlight inside the chloroplast."
    assert quality.grounding_overlap("chlorophyll", ctx) == 1.0
    assert quality.grounding_overlap("mitochondria", ctx) == 0.0


@pytest.mark.parametrize(("pct", "q"), [(100, 5), (80, 4), (60, 3), (39, 2), (0, 0)])
def test_quality_mapping(pct: float, q: int) -> None:
    assert sm2.quality_from_percentage(pct) == q


def test_sm2_progression_and_reset() -> None:
    s = sm2.ReviewState()
    s = sm2.update(s, 5)
    assert (s.repetitions, s.interval_days) == (1, 1)
    s = sm2.update(s, 5)
    assert (s.repetitions, s.interval_days) == (2, 6)
    s = sm2.update(s, 5)
    assert s.interval_days == round(6 * 2.7)  # ease rises after perfect recalls
    failed = sm2.update(s, 1)
    assert (failed.repetitions, failed.interval_days) == (0, 1)
    assert failed.ease_factor >= 1.3


def test_sm2_validates_quality() -> None:
    with pytest.raises(ValueError, match="quality"):
        sm2.update(sm2.ReviewState(), 6)


def test_next_review_adds_interval() -> None:
    now = datetime(2025, 1, 1, tzinfo=UTC)
    assert sm2.next_review(sm2.ReviewState(1, 2.5, 6), now).day == 7
