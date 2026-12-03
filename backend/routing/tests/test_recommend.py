import pytest

from routing.services.recommend import format_duration, recommend, summarize
from routing.services.risk import Risk

L, M, H, S, NT = Risk.LOW, Risk.MODERATE, Risk.HIGH, Risk.SEVERE, Risk.NO_TRAVEL
HOUR = 3600


def route(rid, segments, hours=10.0):
    return summarize(rid, sum(mi for _, mi in segments), hours * HOUR, segments, f"Route {rid}")


def test_summarize_counts_miles_and_weighted_average():
    s = route("A", [(L, 50), (H, 25), (S, 25)])
    assert s.miles_by_level[L] == 50
    assert s.miles_by_level[H] == 25
    assert s.miles_by_level[S] == 25
    assert s.miles_by_level[M] == 0
    assert s.avg_risk == pytest.approx((0 * 50 + 2 * 25 + 3 * 25) / 100)
    assert s.max_level == S
    assert not s.blocked


def test_summarize_zero_length_trip():
    s = summarize("A", 0, 0, [(M, 0)])
    assert s.avg_risk == 1


def test_summarize_requires_checkpoints():
    with pytest.raises(ValueError):
        summarize("A", 0, 0, [])


def test_fewest_severe_miles_wins_over_time():
    a = route("A", [(L, 60), (S, 40)], hours=8)
    b = route("B", [(L, 90), (S, 10)], hours=11)
    rec = recommend([a, b])
    assert rec.recommended_id == "B"
    assert "fewest severe-risk miles (10 mi vs 40 mi on Route A)" in rec.reason
    assert "3 h 00 min slower than Route A" in rec.reason


def test_high_miles_break_severe_tie():
    a = route("A", [(L, 50), (H, 50)])
    b = route("B", [(L, 80), (H, 20)])
    rec = recommend([a, b])
    assert rec.recommended_id == "B"
    assert "high-risk" in rec.reason


def test_average_risk_breaks_severe_and_high_tie():
    a = route("A", [(L, 50), (M, 50)], hours=9)
    b = route("B", [(L, 90), (M, 10)], hours=10)
    rec = recommend([a, b])
    assert rec.recommended_id == "B"
    assert "lowest average risk (0.10 vs 0.50" in rec.reason


def test_time_breaks_full_risk_tie():
    a = route("A", [(L, 100)], hours=10)
    b = route("B", [(L, 100)], hours=9.5)
    rec = recommend([a, b])
    assert rec.recommended_id == "B"
    assert rec.ranking == ["B", "A"]
    assert "fastest (9 h 30 min vs 10 h 00 min" in rec.reason


def test_rounding_noise_does_not_beat_travel_time():
    # tiny differences in average risk round away, so the faster route wins
    a = route("A", [(L, 100.0), (M, 0.001)], hours=9)
    b = route("B", [(L, 100.0)], hours=10)
    assert recommend([a, b]).recommended_id == "A"


def test_no_travel_ranks_before_severe():
    a = route("A", [(L, 95), (NT, 5)])
    b = route("B", [(L, 20), (S, 80)])
    rec = recommend([a, b])
    assert rec.recommended_id == "B"
    assert rec.warnings == ["Route A crosses No Travel conditions."]


def test_all_routes_blocked_warns():
    a = route("A", [(L, 90), (NT, 10)])
    b = route("B", [(L, 95), (NT, 5)])
    rec = recommend([a, b])
    assert rec.recommended_id == "B"
    assert len(rec.warnings) == 1
    assert "Every route crosses No Travel" in rec.warnings[0]


def test_ties_keep_provider_order():
    a, b, c = (route(r, [(L, 100)]) for r in "ABC")
    rec = recommend([a, b, c])
    assert rec.ranking == ["A", "B", "C"]
    assert "ties with Route B" in rec.reason


def test_single_route():
    rec = recommend([route("A", [(L, 100)])])
    assert rec.recommended_id == "A"
    assert "only route" in rec.reason


def test_recommend_requires_routes():
    with pytest.raises(ValueError):
        recommend([])


@pytest.mark.parametrize(
    ("seconds", "text"),
    [(59 * 60, "59 min"), (3600, "1 h 00 min"), (5 * 3600 + 7 * 60, "5 h 07 min")],
)
def test_format_duration(seconds, text):
    assert format_duration(seconds) == text
