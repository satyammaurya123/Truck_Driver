"""Combining wind, rain, snow and load into one checkpoint level."""

from apps.trips.domain.entities import WeatherReading
from apps.trips.domain.enums import RiskFactor, RiskLevel
from apps.trips.domain.risk_evaluator import RiskEvaluator

LIGHT_LOAD_LB = 10_000


def reading(
    wind_mph: float | None = 5,
    rain_in_per_hr: float | None = 0,
    snow_in_per_hr: float | None = 0,
    wind_gust_mph: float | None = None,
) -> WeatherReading:
    return WeatherReading(
        wind_mph=wind_mph,
        wind_gust_mph=wind_gust_mph,
        rain_in_per_hr=rain_in_per_hr,
        snow_in_per_hr=snow_in_per_hr,
    )


def test_calm_weather_is_low() -> None:
    assessment = RiskEvaluator().evaluate(reading(), LIGHT_LOAD_LB)
    assert assessment.level is RiskLevel.LOW
    assert assessment.missing_factors == ()


def test_worst_factor_wins_and_is_stored() -> None:
    assessment = RiskEvaluator().evaluate(reading(wind_mph=30, rain_in_per_hr=0.6), LIGHT_LOAD_LB)
    assert assessment.level is RiskLevel.SEVERE
    assert assessment.deciding_factor is RiskFactor.RAIN
    assert assessment.factor_levels == {
        RiskFactor.WIND: RiskLevel.MODERATE,
        RiskFactor.RAIN: RiskLevel.SEVERE,
        RiskFactor.SNOW: RiskLevel.LOW,
    }


def test_tie_goes_to_the_first_factor_in_fixed_order() -> None:
    assessment = RiskEvaluator().evaluate(reading(wind_mph=40, snow_in_per_hr=1.5), LIGHT_LOAD_LB)
    assert assessment.level is RiskLevel.HIGH
    assert assessment.deciding_factor is RiskFactor.WIND


def test_gusts_are_not_scored() -> None:
    assessment = RiskEvaluator().evaluate(reading(wind_mph=10, wind_gust_mph=80), LIGHT_LOAD_LB)
    assert assessment.level is RiskLevel.LOW


def test_missing_value_makes_the_level_unknown_never_low() -> None:
    assessment = RiskEvaluator().evaluate(reading(rain_in_per_hr=None), LIGHT_LOAD_LB)
    assert assessment.level is RiskLevel.UNKNOWN
    assert assessment.deciding_factor is None
    assert assessment.missing_factors == (RiskFactor.RAIN,)


def test_missing_value_with_known_severe_is_still_unknown() -> None:
    # The missing rain could be No Travel, so Severe is not certain.
    assessment = RiskEvaluator().evaluate(reading(wind_mph=50, rain_in_per_hr=None), LIGHT_LOAD_LB)
    assert assessment.level is RiskLevel.UNKNOWN
    assert assessment.factor_levels[RiskFactor.WIND] is RiskLevel.SEVERE


def test_missing_value_with_known_no_travel_is_no_travel() -> None:
    assessment = RiskEvaluator().evaluate(reading(wind_mph=60, snow_in_per_hr=None), LIGHT_LOAD_LB)
    assert assessment.level is RiskLevel.NO_TRAVEL
    assert assessment.deciding_factor is RiskFactor.WIND
    assert assessment.missing_factors == (RiskFactor.SNOW,)


def test_missing_wind_means_load_rules_cannot_be_judged() -> None:
    assessment = RiskEvaluator().evaluate(reading(wind_mph=None), 60_000)
    assert assessment.level is RiskLevel.UNKNOWN
    assert RiskFactor.LOAD not in assessment.factor_levels


def test_all_values_missing_is_unknown() -> None:
    assessment = RiskEvaluator().evaluate(
        reading(wind_mph=None, rain_in_per_hr=None, snow_in_per_hr=None), LIGHT_LOAD_LB
    )
    assert assessment.level is RiskLevel.UNKNOWN
    assert assessment.factor_levels == {}
