from enum import StrEnum


class RiskLevel(StrEnum):
    """Risk at a checkpoint or along a stretch of road.

    UNKNOWN means weather data was missing. It is never treated as LOW.
    """

    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"
    SEVERE = "severe"
    NO_TRAVEL = "no_travel"
    UNKNOWN = "unknown"

    @property
    def is_known(self) -> bool:
        return self is not RiskLevel.UNKNOWN

    @property
    def severity(self) -> int:
        """Rank used to find the worst level. Higher is worse."""
        if not self.is_known:
            raise ValueError("UNKNOWN has no severity; check is_known first.")
        return _SEVERITY_ORDER.index(self)


_SEVERITY_ORDER = (
    RiskLevel.LOW,
    RiskLevel.MODERATE,
    RiskLevel.HIGH,
    RiskLevel.SEVERE,
    RiskLevel.NO_TRAVEL,
)


class RiskFactor(StrEnum):
    """What produced a risk level. The order also breaks ties for the deciding factor."""

    WIND = "wind"
    RAIN = "rain"
    SNOW = "snow"
    LOAD = "load"
