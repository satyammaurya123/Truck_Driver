"""Route ranking: each criterion, ties, tolerance, Unknown miles and No Travel."""

import pytest

from apps.trips.domain.entities import RouteRiskSummary
from apps.trips.domain.enums import RiskLevel
from apps.trips.domain.ranking import RouteRanker

HOUR_S = 3_600


def route(
    route_id: str,
    *,
    severe: float = 0,
    high: float = 0,
    unknown: float = 0,
    average: float | None = 1.5,
    hours: float = 10,
    no_travel: bool = False,
) -> RouteRiskSummary:
    """A summary with chosen totals; the ranker reads only these fields."""
    return RouteRiskSummary(
        route_id=route_id,
        label=f"Route {route_id}",
        distance_miles=600,
        duration_seconds=int(hours * HOUR_S),
        miles_by_level={
            RiskLevel.SEVERE: severe,
            RiskLevel.HIGH: high,
            RiskLevel.UNKNOWN: unknown,
        },
        average_risk=average,
        has_no_travel=no_travel,
    )


def test_fewest_severe_miles_wins_even_if_slower() -> None:
    result = RouteRanker().recommend([route("A", severe=12.5, hours=9), route("B", hours=12)])
    assert result.recommended_route_id == "B"
    assert result.ranked_route_ids == ("B", "A")
    assert "fewest Severe miles (0.0 vs 12.5 on Route A)" in result.reason


def test_high_miles_break_a_severe_tie() -> None:
    result = RouteRanker().recommend([route("A", severe=5, high=30), route("B", severe=5, high=10)])
    assert result.recommended_route_id == "B"
    assert "fewest High miles (10.0 vs 30.0 on Route A)" in result.reason


def test_average_risk_breaks_a_severe_and_high_tie() -> None:
    result = RouteRanker().recommend([route("A", average=1.8), route("B", average=1.2)])
    assert result.recommended_route_id == "B"
    assert "lowest average risk (1.20 vs 1.80 on Route A)" in result.reason


def test_travel_time_breaks_a_full_risk_tie() -> None:
    result = RouteRanker().recommend([route("A", hours=11), route("B", hours=10.5)])
    assert result.recommended_route_id == "B"
    assert "fastest (10 h 30 min vs 11 h 00 min on Route A)" in result.reason


def test_complete_tie_keeps_input_order() -> None:
    result = RouteRanker().recommend([route("A"), route("B")])
    assert result.recommended_route_id == "A"
    assert "tie on every criterion" in result.reason


def test_float_noise_is_not_a_difference() -> None:
    result = RouteRanker().recommend(
        [route("A", severe=12.5, hours=11), route("B", severe=12.499999999, hours=10)]
    )
    assert result.recommended_route_id == "B"
    assert "fastest" in result.reason


def test_no_travel_route_is_excluded_even_if_it_is_best_otherwise() -> None:
    result = RouteRanker().recommend(
        [route("A", no_travel=True, hours=8), route("B", severe=20), route("C", severe=30)]
    )
    assert result.recommended_route_id == "B"
    assert result.excluded_route_ids == ("A",)
    assert "Excluded for a No Travel checkpoint: Route A." in result.reason


def test_single_route_left_after_exclusion() -> None:
    result = RouteRanker().recommend([route("A", no_travel=True), route("B", severe=40)])
    assert result.recommended_route_id == "B"
    assert "only route without a No Travel checkpoint" in result.reason


def test_every_route_no_travel_recommends_none_and_suggests_later_departure() -> None:
    result = RouteRanker().recommend([route("A", no_travel=True), route("B", no_travel=True)])
    assert result.recommended_route_id is None
    assert result.ranked_route_ids == ()
    assert result.excluded_route_ids == ("A", "B")
    assert "later departure" in result.reason


def test_no_routes_recommends_none() -> None:
    result = RouteRanker().recommend([])
    assert result.recommended_route_id is None


def test_complete_weather_data_ranks_ahead_of_unknown_miles() -> None:
    result = RouteRanker().recommend([route("A", unknown=15), route("B", severe=40)])
    assert result.recommended_route_id == "B"
    assert "complete weather data; Route A has 15.0 miles with unknown weather" in result.reason


def test_when_every_route_has_unknown_miles_the_usual_order_applies_with_a_note() -> None:
    result = RouteRanker().recommend(
        [route("A", unknown=15, severe=10), route("B", unknown=40, severe=0)]
    )
    assert result.recommended_route_id == "B"
    assert "Weather data is missing for 40.0 miles of this route." in result.reason


def test_route_with_no_known_weather_ranks_last_on_average() -> None:
    result = RouteRanker().recommend(
        [route("A", unknown=600, average=None), route("B", unknown=5, average=3.9)]
    )
    assert result.recommended_route_id == "B"


def test_tolerance_treats_miles_in_the_same_bucket_as_a_tie() -> None:
    routes = [route("A", severe=4.5, high=0), route("B", severe=3, high=20)]
    assert RouteRanker(tolerance_miles=0).recommend(routes).recommended_route_id == "B"
    # 3 and 4.5 both fall in the 0 to 5 bucket, so High miles decide.
    assert RouteRanker(tolerance_miles=5).recommend(routes).recommended_route_id == "A"


def test_tolerance_buckets_have_fixed_edges() -> None:
    # 4.9 and 5.1 are only 0.2 apart but sit in different 5-mile buckets.
    routes = [route("A", severe=5.1, high=0), route("B", severe=4.9, high=20)]
    assert RouteRanker(tolerance_miles=5).recommend(routes).recommended_route_id == "B"


@pytest.mark.parametrize("tolerance", [-1, float("nan")])
def test_invalid_tolerance_is_rejected(tolerance: float) -> None:
    with pytest.raises(ValueError):
        RouteRanker(tolerance_miles=tolerance)
