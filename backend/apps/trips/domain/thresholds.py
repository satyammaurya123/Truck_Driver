"""Weather thresholds from the brief, kept as data in one place.

A value takes the highest level whose threshold it meets. Bands that share an edge
give the shared value to the higher level, so most thresholds include their start
value. Rain and snow No Travel start just above the edge: the brief says "> 1.00"
and "> 3.0", so 1.00 in/hr rain and 3.0 in/hr snow are Severe.
"""

from dataclasses import dataclass

from .enums import RiskFactor, RiskLevel

# Rounding to 6 decimals removes float noise (0.01 + 0.09 gives 0.0999...)
# without changing any real reading, which has at most 3 decimals.
_FLOAT_NOISE_DECIMALS = 6


@dataclass(frozen=True)
class LevelThreshold:
    """The value at which a level starts."""

    level: RiskLevel
    starts_at: float
    includes_start: bool = True

    def is_met_by(self, value: float) -> bool:
        if self.includes_start:
            return value >= self.starts_at
        return value > self.starts_at


@dataclass(frozen=True)
class ConditionScale:
    """Maps one weather measurement to a risk level. Thresholds go from mild to worst."""

    factor: RiskFactor
    unit: str
    thresholds: tuple[LevelThreshold, ...]

    def level_for(self, value: float) -> RiskLevel:
        value = round(value, _FLOAT_NOISE_DECIMALS)
        level = RiskLevel.LOW
        for threshold in self.thresholds:
            if threshold.is_met_by(value):
                level = threshold.level
        return level


WIND_SCALE = ConditionScale(
    factor=RiskFactor.WIND,
    unit="mph",
    thresholds=(
        LevelThreshold(RiskLevel.MODERATE, 25),
        LevelThreshold(RiskLevel.HIGH, 35),
        LevelThreshold(RiskLevel.SEVERE, 45),
        LevelThreshold(RiskLevel.NO_TRAVEL, 55),
    ),
)

RAIN_SCALE = ConditionScale(
    factor=RiskFactor.RAIN,
    unit="in/hr",
    thresholds=(
        LevelThreshold(RiskLevel.MODERATE, 0.10),
        LevelThreshold(RiskLevel.HIGH, 0.25),
        LevelThreshold(RiskLevel.SEVERE, 0.50),
        LevelThreshold(RiskLevel.NO_TRAVEL, 1.00, includes_start=False),
    ),
)

SNOW_SCALE = ConditionScale(
    factor=RiskFactor.SNOW,
    unit="in/hr",
    thresholds=(
        LevelThreshold(RiskLevel.MODERATE, 0.5),
        LevelThreshold(RiskLevel.HIGH, 1.0),
        LevelThreshold(RiskLevel.SEVERE, 2.0),
        LevelThreshold(RiskLevel.NO_TRAVEL, 3.0, includes_start=False),
    ),
)

DEFAULT_SCALES: tuple[ConditionScale, ...] = (WIND_SCALE, RAIN_SCALE, SNOW_SCALE)
