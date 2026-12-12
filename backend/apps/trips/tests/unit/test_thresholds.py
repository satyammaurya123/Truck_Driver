"""Every weather threshold at, just below and just above its boundary."""

import pytest

from apps.trips.domain.enums import RiskLevel
from apps.trips.domain.thresholds import RAIN_SCALE, SNOW_SCALE, WIND_SCALE

L, M, H, S, NT = (
    RiskLevel.LOW,
    RiskLevel.MODERATE,
    RiskLevel.HIGH,
    RiskLevel.SEVERE,
    RiskLevel.NO_TRAVEL,
)


@pytest.mark.parametrize(
    ("wind_mph", "expected"),
    [
        (0, L),
        (24.9, L), (25, M), (25.1, M),
        (34.9, M), (35, H), (35.1, H),
        (44.9, H), (45, S), (45.1, S),
        (54.9, S), (55, NT), (55.1, NT),
    ],
)  # fmt: skip
def test_wind_levels(wind_mph: float, expected: RiskLevel) -> None:
    assert WIND_SCALE.level_for(wind_mph) is expected


@pytest.mark.parametrize(
    ("rain_in_per_hr", "expected"),
    [
        (0, L),
        (0.09, L), (0.10, M), (0.11, M),
        (0.24, M), (0.25, H), (0.26, H),
        (0.49, H), (0.50, S), (0.51, S),
        # "0.50 to 1.00" is Severe and No Travel is "> 1.00", so 1.00 stays Severe.
        (0.99, S), (1.00, S), (1.01, NT),
    ],
)  # fmt: skip
def test_rain_levels(rain_in_per_hr: float, expected: RiskLevel) -> None:
    assert RAIN_SCALE.level_for(rain_in_per_hr) is expected


@pytest.mark.parametrize(
    ("snow_in_per_hr", "expected"),
    [
        (0, L),
        (0.4, L), (0.5, M), (0.6, M),
        (0.9, M), (1.0, H), (1.1, H),
        (1.9, H), (2.0, S), (2.1, S),
        # "2.0 to 3.0" is Severe and No Travel is "> 3.0", so 3.0 stays Severe.
        (2.9, S), (3.0, S), (3.1, NT),
    ],
)  # fmt: skip
def test_snow_levels(snow_in_per_hr: float, expected: RiskLevel) -> None:
    assert SNOW_SCALE.level_for(snow_in_per_hr) is expected


def test_float_noise_does_not_move_a_value_below_its_boundary() -> None:
    rain_plus_showers = 0.01 + 0.09  # gives 0.09999999999999999 in floating point
    assert RAIN_SCALE.level_for(rain_plus_showers) is M
