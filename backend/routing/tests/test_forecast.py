from datetime import UTC, datetime

import pytest

from routing.services.forecast import accumulated_index, instant_index

T0 = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)  # first hourly timestamp


def at(h: int, m: int = 0) -> datetime:
    return T0.replace(hour=h, minute=m)


@pytest.mark.parametrize(
    ("eta", "idx"),
    [(at(12), 0), (at(12, 29), 0), (at(12, 30), 1), (at(14, 20), 2), (at(14, 45), 3)],
)
def test_instant_uses_nearest_hour(eta, idx):
    assert instant_index(eta, T0, 48) == idx


@pytest.mark.parametrize(
    ("eta", "idx"),
    [(at(12), 1), (at(12, 59), 1), (at(14, 20), 3), (at(15), 4)],
)
def test_accumulated_uses_hour_bucket_containing_eta(eta, idx):
    # value stamped 15:00 is the 14:00-15:00 total, so 14:20 -> index 3 (15:00)
    assert accumulated_index(eta, T0, 48) == idx


def test_outside_forecast_returns_none():
    assert instant_index(at(11), T0, 48) is None
    assert instant_index(at(12), T0, 0) is None
    assert accumulated_index(at(13), T0, 2) is None  # needs index 2
