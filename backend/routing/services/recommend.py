"""Route summaries and the recommendation.

The brief's order of preference is:
  1. fewest Severe miles  2. fewest High miles  3. lowest average risk  4. shortest travel time.
No Travel miles come before all of these (the brief doesn't rank them, but they are worse than
Severe): a route that crosses No Travel weather is only recommended if every route does.

Miles are compared to 0.1 mi and average risk to 0.01, so rounding noise can't decide a
recommendation that should come down to travel time.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from .risk import Risk


@dataclass(frozen=True, slots=True)
class RouteSummary:
    route_id: str
    name: str
    distance_mi: float
    duration_s: float
    miles_by_level: dict[Risk, float]
    avg_risk: float  # distance-weighted mean of levels, 0 (Low) to 4 (No Travel)
    max_level: Risk

    @property
    def blocked(self) -> bool:
        return self.miles_by_level[Risk.NO_TRAVEL] > 0


def summarize(
    route_id: str,
    distance_mi: float,
    duration_s: float,
    segments: Iterable[tuple[Risk, float]],
    name: str | None = None,
) -> RouteSummary:
    """Summarize a route from (level, miles) pairs, one per checkpoint."""
    segments = list(segments)
    if not segments:
        raise ValueError("a route needs at least one checkpoint")
    miles = {level: 0.0 for level in Risk}
    for level, mi in segments:
        miles[level] += mi
    total = sum(mi for _, mi in segments)
    if total > 0:
        avg = sum(level * mi for level, mi in segments) / total
    else:  # a zero-length trip: one checkpoint with no road around it
        avg = float(max(level for level, _ in segments))
    return RouteSummary(
        route_id=route_id,
        name=name or route_id,
        distance_mi=distance_mi,
        duration_s=duration_s,
        miles_by_level=miles,
        avg_risk=avg,
        max_level=max(level for level, _ in segments),
    )


def sort_key(s: RouteSummary) -> tuple[float, float, float, float, float]:
    return (
        round(s.miles_by_level[Risk.NO_TRAVEL], 1),
        round(s.miles_by_level[Risk.SEVERE], 1),
        round(s.miles_by_level[Risk.HIGH], 1),
        round(s.avg_risk, 2),
        s.duration_s,
    )


@dataclass(frozen=True, slots=True)
class Recommendation:
    recommended_id: str
    ranking: list[str]  # route ids, best first
    reason: str
    warnings: list[str] = field(default_factory=list)


def format_duration(seconds: float) -> str:
    minutes = round(seconds / 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes:02d} min" if hours else f"{minutes} min"


def _fmt_mi(mi: float) -> str:
    return f"{mi:.0f} mi" if mi >= 10 or mi == 0 else f"{mi:.1f} mi"


def _reason(best: RouteSummary, runner: RouteSummary) -> str:
    """Name the first criterion that separates the winner from the runner-up."""
    a, b = sort_key(best), sort_key(runner)
    labels = ["No Travel", "severe-risk", "high-risk"]
    for i, label in enumerate(labels):
        if a[i] != b[i]:
            level = (Risk.NO_TRAVEL, Risk.SEVERE, Risk.HIGH)[i]
            return (
                f"{best.name} has the fewest {label} miles "
                f"({_fmt_mi(best.miles_by_level[level])} vs "
                f"{_fmt_mi(runner.miles_by_level[level])} on {runner.name})."
            )
    if a[3] != b[3]:
        return (
            f"{best.name} ties on severe and high-risk miles but has the lowest average risk "
            f"({best.avg_risk:.2f} vs {runner.avg_risk:.2f} on {runner.name})."
        )
    if a[4] != b[4]:
        return (
            f"{best.name} ties on weather risk and is the fastest "
            f"({format_duration(best.duration_s)} vs {format_duration(runner.duration_s)} "
            f"on {runner.name})."
        )
    return f"{best.name} ties with {runner.name} on risk and time."


def recommend(summaries: Sequence[RouteSummary]) -> Recommendation:
    if not summaries:
        raise ValueError("no routes to compare")
    ranked = sorted(summaries, key=sort_key)  # stable: ties keep provider order
    best = ranked[0]

    if len(ranked) == 1:
        reason = f"{best.name} is the only route available."
    else:
        reason = _reason(best, ranked[1])
        fastest = min(summaries, key=lambda s: s.duration_s)
        slower_by = best.duration_s - fastest.duration_s
        if fastest is not best and slower_by >= 60:
            reason += (
                f" It is {format_duration(slower_by)} slower than {fastest.name}, "
                f"the trade-off for less weather risk."
            )

    warnings = []
    if best.blocked:
        warnings.append(
            "Every route crosses No Travel conditions. Consider a later departure or a "
            "lighter load."
        )
    else:
        for s in ranked[1:]:
            if s.blocked:
                warnings.append(f"{s.name} crosses No Travel conditions.")

    return Recommendation(
        recommended_id=best.route_id,
        ranking=[s.route_id for s in ranked],
        reason=reason,
        warnings=warnings,
    )
