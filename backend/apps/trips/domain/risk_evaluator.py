from collections.abc import Sequence

from .entities import RiskAssessment, WeatherReading
from .enums import RiskFactor, RiskLevel
from .load_rules import DEFAULT_LOAD_RULES, LoadRule
from .thresholds import DEFAULT_SCALES, ConditionScale


class RiskEvaluator:
    """Scores one weather reading for a given load.

    The result is the worst of the wind, rain, snow and load-rule levels. Thresholds
    and rules are injected, so tests and future settings can swap them.
    """

    def __init__(
        self,
        scales: Sequence[ConditionScale] = DEFAULT_SCALES,
        load_rules: Sequence[LoadRule] = DEFAULT_LOAD_RULES,
    ) -> None:
        self._scales = tuple(scales)
        self._load_rules = tuple(load_rules)

    def evaluate(self, reading: WeatherReading, load_weight_lb: int) -> RiskAssessment:
        # Insertion order (wind, rain, snow, load) decides ties for the deciding factor.
        factor_levels: dict[RiskFactor, RiskLevel] = {}
        missing_factors: list[RiskFactor] = []

        for scale in self._scales:
            value = _measurement(reading, scale.factor)
            if value is None:
                missing_factors.append(scale.factor)
            else:
                factor_levels[scale.factor] = scale.level_for(value)

        # Load rules depend on wind, so they cannot be judged when wind is missing.
        if reading.wind_mph is not None:
            load_level = self._load_level(reading.wind_mph, load_weight_lb)
            if load_level is not None:
                factor_levels[RiskFactor.LOAD] = load_level

        return _combine(factor_levels, tuple(missing_factors))

    def _load_level(self, wind_mph: float, load_weight_lb: int) -> RiskLevel | None:
        levels = [
            level
            for rule in self._load_rules
            if (level := rule.level_for(wind_mph, load_weight_lb)) is not None
        ]
        return max(levels, key=lambda level: level.severity, default=None)


def _measurement(reading: WeatherReading, factor: RiskFactor) -> float | None:
    match factor:
        case RiskFactor.WIND:
            return reading.wind_mph
        case RiskFactor.RAIN:
            return reading.rain_in_per_hr
        case RiskFactor.SNOW:
            return reading.snow_in_per_hr
        case _:
            raise ValueError(f"{factor} is not a weather measurement.")


def _combine(
    factor_levels: dict[RiskFactor, RiskLevel], missing_factors: tuple[RiskFactor, ...]
) -> RiskAssessment:
    if not factor_levels:
        return RiskAssessment(RiskLevel.UNKNOWN, None, factor_levels, missing_factors)

    # max() returns the first of equal items, so ties go to the earlier factor.
    deciding_factor = max(factor_levels, key=lambda factor: factor_levels[factor].severity)
    worst_level = factor_levels[deciding_factor]

    # A missing value could hide a worse level, so the result is Unknown,
    # unless the known data is already No Travel: nothing can be worse than that.
    if missing_factors and worst_level is not RiskLevel.NO_TRAVEL:
        return RiskAssessment(RiskLevel.UNKNOWN, None, factor_levels, missing_factors)

    return RiskAssessment(worst_level, deciding_factor, factor_levels, missing_factors)
