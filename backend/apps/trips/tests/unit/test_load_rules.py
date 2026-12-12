"""Every load rule at 30,000, 30,001, 40,000 and 40,001 lb, plus wind band edges."""

import pytest

from apps.trips.domain.entities import WeatherReading
from apps.trips.domain.enums import RiskFactor, RiskLevel
from apps.trips.domain.risk_evaluator import RiskEvaluator

LOAD_EDGES_LB = (30_000, 30_001, 40_000, 40_001)


def evaluate_wind(wind_mph: float, load_weight_lb: int) -> RiskLevel:
    reading = WeatherReading(
        wind_mph=wind_mph, wind_gust_mph=None, rain_in_per_hr=0, snow_in_per_hr=0
    )
    return RiskEvaluator().evaluate(reading, load_weight_lb).level


@pytest.mark.parametrize("load_weight_lb", (1, *LOAD_EDGES_LB))
def test_wind_55_or_more_is_no_travel_for_any_load(load_weight_lb: int) -> None:
    assert evaluate_wind(55, load_weight_lb) is RiskLevel.NO_TRAVEL


@pytest.mark.parametrize(
    ("load_weight_lb", "expected"),
    [
        (30_000, RiskLevel.SEVERE),  # wind alone
        (30_001, RiskLevel.NO_TRAVEL),
        (40_000, RiskLevel.NO_TRAVEL),
        (40_001, RiskLevel.NO_TRAVEL),
    ],
)
def test_wind_45_to_55_with_load_over_30000_is_no_travel(
    load_weight_lb: int, expected: RiskLevel
) -> None:
    assert evaluate_wind(50, load_weight_lb) is expected


@pytest.mark.parametrize(
    ("load_weight_lb", "expected"),
    [
        (30_000, RiskLevel.HIGH),  # wind alone
        (30_001, RiskLevel.HIGH),
        (40_000, RiskLevel.HIGH),
        (40_001, RiskLevel.SEVERE),
    ],
)
def test_wind_35_to_45_with_load_over_40000_is_severe(
    load_weight_lb: int, expected: RiskLevel
) -> None:
    assert evaluate_wind(40, load_weight_lb) is expected


@pytest.mark.parametrize(
    ("wind_mph", "expected"),
    [
        (34.9, RiskLevel.MODERATE),  # below every load rule
        (35, RiskLevel.SEVERE),
        (44.9, RiskLevel.SEVERE),
        (45, RiskLevel.NO_TRAVEL),
        (54.9, RiskLevel.NO_TRAVEL),
        (55, RiskLevel.NO_TRAVEL),
    ],
)
def test_wind_band_edges_with_heaviest_load(wind_mph: float, expected: RiskLevel) -> None:
    assert evaluate_wind(wind_mph, 60_000) is expected


def test_load_rule_is_the_deciding_factor_when_it_raises_the_level() -> None:
    reading = WeatherReading(wind_mph=40, wind_gust_mph=None, rain_in_per_hr=0, snow_in_per_hr=0)
    assessment = RiskEvaluator().evaluate(reading, 40_001)
    assert assessment.deciding_factor is RiskFactor.LOAD
    assert assessment.factor_levels[RiskFactor.WIND] is RiskLevel.HIGH


def test_wind_decides_when_wind_and_load_rule_give_the_same_level() -> None:
    reading = WeatherReading(wind_mph=60, wind_gust_mph=None, rain_in_per_hr=0, snow_in_per_hr=0)
    assessment = RiskEvaluator().evaluate(reading, 50_000)
    assert assessment.level is RiskLevel.NO_TRAVEL
    assert assessment.deciding_factor is RiskFactor.WIND
