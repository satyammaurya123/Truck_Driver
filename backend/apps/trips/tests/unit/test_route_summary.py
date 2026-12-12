"""Checkpoint coverage, miles per level and the distance-weighted average."""

import pytest

from apps.trips.domain.entities import CheckpointRisk
from apps.trips.domain.enums import RiskLevel
from apps.trips.domain.route_summary import coverage_miles, summarize_route


def test_each_checkpoint_covers_halfway_to_its_neighbors() -> None:
    # Checkpoints at 0, 25, 50 and the destination at 60.
    assert coverage_miles([0, 25, 50, 60], 60) == [12.5, 25, 17.5, 5]


def test_coverage_adds_up_to_route_length() -> None:
    miles = [0, 10, 20, 30, 40, 47.3]
    assert sum(coverage_miles(miles, 47.3)) == pytest.approx(47.3)


def test_short_route_with_only_start_and_destination() -> None:
    assert coverage_miles([0, 8], 8) == [4, 4]


@pytest.mark.parametrize(
    ("miles", "length"),
    [
        ([], 10),  # no checkpoints
        ([0, 20, 10], 30),  # not increasing
        ([0, 10, 10], 10),  # duplicate
        ([0, 40], 30),  # beyond the route
        ([-1, 10], 10),  # before the start
    ],
)
def test_invalid_checkpoint_miles_are_rejected(miles: list[float], length: float) -> None:
    with pytest.raises(ValueError):
        coverage_miles(miles, length)


def test_summary_counts_miles_per_level() -> None:
    summary = summarize_route(
        route_id="r1",
        label="Route 1",
        distance_miles=60,
        duration_seconds=3_600,
        checkpoints=[
            CheckpointRisk(0, RiskLevel.LOW),
            CheckpointRisk(25, RiskLevel.HIGH),
            CheckpointRisk(50, RiskLevel.SEVERE),
            CheckpointRisk(60, RiskLevel.SEVERE),
        ],
    )
    assert summary.miles_by_level[RiskLevel.LOW] == 12.5
    assert summary.high_miles == 25
    assert summary.severe_miles == 22.5
    assert summary.unknown_miles == 0
    assert sum(summary.miles_by_level.values()) == pytest.approx(60)
    # (1 * 12.5 + 3 * 25 + 4 * 22.5) / 60
    assert summary.average_risk == pytest.approx(177.5 / 60)
    assert summary.has_no_travel is False


def test_average_leaves_out_unknown_miles() -> None:
    summary = summarize_route(
        "r1",
        "Route 1",
        20,
        1_800,
        [CheckpointRisk(0, RiskLevel.HIGH), CheckpointRisk(20, RiskLevel.UNKNOWN)],
    )
    assert summary.unknown_miles == 10
    assert summary.average_risk == 3


def test_average_is_none_when_every_mile_is_unknown() -> None:
    summary = summarize_route(
        "r1",
        "Route 1",
        20,
        1_800,
        [CheckpointRisk(0, RiskLevel.UNKNOWN), CheckpointRisk(20, RiskLevel.UNKNOWN)],
    )
    assert summary.average_risk is None


def test_any_no_travel_checkpoint_flags_the_route() -> None:
    summary = summarize_route(
        "r1",
        "Route 1",
        20,
        1_800,
        [CheckpointRisk(0, RiskLevel.LOW), CheckpointRisk(20, RiskLevel.NO_TRAVEL)],
    )
    assert summary.has_no_travel is True
