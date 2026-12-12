"""Load-weight rules from the brief, kept as data in one place.

Each rule raises the risk for a wind band when the load is heavier than a limit.
Risk rules use the load weight alone, not the truck's gross weight.
"""

from dataclasses import dataclass

from .enums import RiskLevel

# Validation requires at least 1 lb, so "heavier than 0 lb" means any load.
ANY_LOAD_LB = 0


@dataclass(frozen=True)
class LoadRule:
    """Applies when wind is in [wind_from_mph, wind_below_mph) and load > load_over_lb.

    All rules share this shape, so one data class covers them. A different kind of
    rule would justify an interface; none exists yet.
    """

    wind_from_mph: float
    wind_below_mph: float | None  # None: no upper limit
    load_over_lb: int
    level: RiskLevel

    def level_for(self, wind_mph: float, load_weight_lb: int) -> RiskLevel | None:
        """The level this rule sets, or None if it does not apply."""
        in_wind_band = wind_mph >= self.wind_from_mph and (
            self.wind_below_mph is None or wind_mph < self.wind_below_mph
        )
        if in_wind_band and load_weight_lb > self.load_over_lb:
            return self.level
        return None


DEFAULT_LOAD_RULES: tuple[LoadRule, ...] = (
    LoadRule(
        wind_from_mph=55, wind_below_mph=None, load_over_lb=ANY_LOAD_LB, level=RiskLevel.NO_TRAVEL
    ),
    LoadRule(wind_from_mph=45, wind_below_mph=55, load_over_lb=30_000, level=RiskLevel.NO_TRAVEL),
    LoadRule(wind_from_mph=35, wind_below_mph=45, load_over_lb=40_000, level=RiskLevel.SEVERE),
)
