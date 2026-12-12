"""Turns checkpoint risk levels into miles per level and an average risk for a route."""

from collections.abc import Mapping, Sequence
from itertools import pairwise

from .entities import CheckpointRisk, RouteRiskSummary
from .enums import RiskLevel

# Weights for the distance-weighted average from the brief (Low 1 to Severe 4).
# No Travel routes are never ranked; its weight of 5 is only for display.
# Unknown has no weight: its miles are left out of the average.
RISK_SCORE: Mapping[RiskLevel, int] = {
    RiskLevel.LOW: 1,
    RiskLevel.MODERATE: 2,
    RiskLevel.HIGH: 3,
    RiskLevel.SEVERE: 4,
    RiskLevel.NO_TRAVEL: 5,
}


def coverage_miles(checkpoint_miles: Sequence[float], route_length_miles: float) -> list[float]:
    """Miles of road each checkpoint stands for.

    Each checkpoint covers the road halfway to its neighbors; the first starts at
    mile 0 and the last ends at the route's end. The results add up to the length.
    """
    if not checkpoint_miles:
        raise ValueError("At least one checkpoint is needed.")
    if any(later <= earlier for earlier, later in pairwise(checkpoint_miles)):
        raise ValueError("Checkpoint miles must be strictly increasing.")
    if checkpoint_miles[0] < 0 or checkpoint_miles[-1] > route_length_miles:
        raise ValueError("Checkpoint miles must lie within the route.")

    midpoints = [(earlier + later) / 2 for earlier, later in pairwise(checkpoint_miles)]
    boundaries = [0.0, *midpoints, route_length_miles]
    return [end - start for start, end in pairwise(boundaries)]


def summarize_route(
    route_id: str,
    label: str,
    distance_miles: float,
    duration_seconds: int,
    checkpoints: Sequence[CheckpointRisk],
) -> RouteRiskSummary:
    coverages = coverage_miles([checkpoint.mile for checkpoint in checkpoints], distance_miles)

    miles_by_level = dict.fromkeys(RiskLevel, 0.0)
    for checkpoint, miles in zip(checkpoints, coverages, strict=True):
        miles_by_level[checkpoint.level] += miles

    return RouteRiskSummary(
        route_id=route_id,
        label=label,
        distance_miles=distance_miles,
        duration_seconds=duration_seconds,
        miles_by_level=miles_by_level,
        average_risk=average_risk(miles_by_level),
        # Judged per checkpoint, not by miles, so a No Travel point always counts.
        has_no_travel=any(checkpoint.level is RiskLevel.NO_TRAVEL for checkpoint in checkpoints),
    )


def average_risk(miles_by_level: Mapping[RiskLevel, float]) -> float | None:
    """Distance-weighted average over miles with known weather, or None if there are none."""
    known_miles = sum(miles for level, miles in miles_by_level.items() if level in RISK_SCORE)
    if known_miles == 0:
        return None
    weighted = sum(
        RISK_SCORE[level] * miles for level, miles in miles_by_level.items() if level in RISK_SCORE
    )
    return weighted / known_miles
