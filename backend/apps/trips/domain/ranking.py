import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from .entities import Recommendation, RouteRiskSummary

DEFAULT_TOLERANCE_MILES = 0.0
SECONDS_PER_MINUTE = 60
MINUTES_PER_HOUR = 60

# With no tolerance, miles are compared to 0.01 mile so float noise is not a difference.
_MILE_DECIMALS = 2
_AVERAGE_DECIMALS = 3
_FLOAT_NOISE_DECIMALS = 6


@dataclass(frozen=True)
class _Criterion:
    """One ranking step: a sort key (lower is better) and how to explain a win on it."""

    key: Callable[[RouteRiskSummary], float]
    explain: Callable[[RouteRiskSummary, RouteRiskSummary], str]


class RouteRanker:
    """Picks the safest route and says why.

    Order: drop routes with any No Travel checkpoint; complete weather data first;
    then fewest Severe miles, fewest High miles, lowest average risk, shortest time.
    """

    def __init__(self, tolerance_miles: float = DEFAULT_TOLERANCE_MILES) -> None:
        # Written as "not >=" so NaN is rejected too.
        if not tolerance_miles >= 0:
            raise ValueError("tolerance_miles must be zero or more.")
        self._tolerance_miles = tolerance_miles
        self._criteria = (
            _Criterion(lambda s: float(s.unknown_miles > 0), _explain_complete_data),
            _Criterion(lambda s: self._bucket(s.severe_miles), _explain_severe),
            _Criterion(lambda s: self._bucket(s.high_miles), _explain_high),
            _Criterion(_average_key, _explain_average),
            _Criterion(lambda s: float(s.duration_seconds), _explain_duration),
        )

    def recommend(self, routes: Sequence[RouteRiskSummary]) -> Recommendation:
        excluded = [route for route in routes if route.has_no_travel]
        # sorted() is stable: routes that tie on every criterion keep their input order.
        ranked = sorted((route for route in routes if not route.has_no_travel), key=self._sort_key)
        excluded_ids = tuple(route.route_id for route in excluded)

        if not ranked:
            return Recommendation(None, _no_route_reason(routes), (), excluded_ids)

        best = ranked[0]
        reason = self._reason(best, ranked, has_excluded=bool(excluded))
        if excluded:
            labels = ", ".join(route.label for route in excluded)
            reason += f" Excluded for a No Travel checkpoint: {labels}."
        if best.unknown_miles > 0:
            reason += f" Weather data is missing for {best.unknown_miles:.1f} miles of this route."

        return Recommendation(
            best.route_id, reason, tuple(route.route_id for route in ranked), excluded_ids
        )

    def _sort_key(self, route: RouteRiskSummary) -> tuple[float, ...]:
        return tuple(criterion.key(route) for criterion in self._criteria)

    def _bucket(self, miles: float) -> float:
        """Fixed buckets make "close enough" a tie while keeping the sort consistent.

        Comparing |a - b| <= tolerance instead would not be transitive: A ties B and
        B ties C, yet A beats C. The cost: 4.9 and 5.1 fall in different 5-mile buckets.
        """
        if self._tolerance_miles == 0:
            return round(miles, _MILE_DECIMALS)
        # Round first so a value like 9.9999999 does not drop into the lower bucket.
        return float(math.floor(round(miles / self._tolerance_miles, _FLOAT_NOISE_DECIMALS)))

    def _reason(
        self, best: RouteRiskSummary, ranked: Sequence[RouteRiskSummary], *, has_excluded: bool
    ) -> str:
        if len(ranked) == 1:
            if has_excluded:
                return f"{best.label} is the only route without a No Travel checkpoint."
            return f"{best.label} is the only route found."
        runner_up = ranked[1]
        for criterion in self._criteria:
            if criterion.key(best) != criterion.key(runner_up):
                return criterion.explain(best, runner_up)
        return (
            f"{best.label} and {runner_up.label} tie on every criterion; "
            f"{best.label} is listed first."
        )


def _average_key(route: RouteRiskSummary) -> float:
    if route.average_risk is None:
        return math.inf
    return round(route.average_risk, _AVERAGE_DECIMALS)


def _no_route_reason(routes: Sequence[RouteRiskSummary]) -> str:
    if not routes:
        return "No routes were found, so there is nothing to recommend."
    return (
        "Every route has at least one No Travel checkpoint, so no route is recommended. "
        "Try a later departure."
    )


def _explain_complete_data(best: RouteRiskSummary, other: RouteRiskSummary) -> str:
    return (
        f"{best.label} has complete weather data; {other.label} has "
        f"{other.unknown_miles:.1f} miles with unknown weather."
    )


def _explain_severe(best: RouteRiskSummary, other: RouteRiskSummary) -> str:
    return (
        f"{best.label} has the fewest Severe miles "
        f"({best.severe_miles:.1f} vs {other.severe_miles:.1f} on {other.label})."
    )


def _explain_high(best: RouteRiskSummary, other: RouteRiskSummary) -> str:
    return (
        f"Severe miles are tied; {best.label} has the fewest High miles "
        f"({best.high_miles:.1f} vs {other.high_miles:.1f} on {other.label})."
    )


def _explain_average(best: RouteRiskSummary, other: RouteRiskSummary) -> str:
    return (
        f"Severe and High miles are tied; {best.label} has the lowest average risk "
        f"({_format_average(best)} vs {_format_average(other)} on {other.label})."
    )


def _explain_duration(best: RouteRiskSummary, other: RouteRiskSummary) -> str:
    return (
        f"Risk is tied; {best.label} is the fastest "
        f"({_format_duration(best.duration_seconds)} vs "
        f"{_format_duration(other.duration_seconds)} on {other.label})."
    )


def _format_average(route: RouteRiskSummary) -> str:
    return "n/a" if route.average_risk is None else f"{route.average_risk:.2f}"


def _format_duration(seconds: int) -> str:
    total_minutes = round(seconds / SECONDS_PER_MINUTE)
    hours, minutes = divmod(total_minutes, MINUTES_PER_HOUR)
    return f"{hours} h {minutes:02d} min"
