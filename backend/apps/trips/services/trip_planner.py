"""Plans a trip: routes, checkpoints, weather, risk and a recommendation."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from apps.trips.domain.corridor import MAX_HEATMAP_CELLS, CorridorGrid, corridor_grid
from apps.trips.domain.entities import (
    Checkpoint,
    CheckpointRisk,
    GeoPoint,
    PointForecast,
    Recommendation,
    RiskAssessment,
    Route,
    RouteRiskSummary,
    WeatherReading,
)
from apps.trips.domain.geo import distance_miles
from apps.trips.domain.heatmap import HEATMAP_LAST_HOUR, Heatmap, HeatmapCell, heatmap_moments
from apps.trips.domain.local_time import NonexistentLocalTimeError, local_to_utc
from apps.trips.domain.ranking import RouteRanker
from apps.trips.domain.risk_evaluator import RiskEvaluator
from apps.trips.domain.route_summary import summarize_route
from apps.trips.domain.sampling import sample_route
from apps.trips.providers.interfaces import ForecastRequest, GeocodingProvider, WeatherProvider
from core.errors import InvalidInputError

from .route_options import RouteOptionsFinder

# Open-Meteo forecasts 16 days ahead. Departing up to 7 days ahead leaves room for
# a multi-day trip and the 48-hour heatmap inside that range.
MAX_DEPARTURE_AHEAD = timedelta(days=7)
# Filling in the form takes time, so "now" may be a few minutes old when it arrives.
# Under 30 minutes, the nearest weather hour is never before today's first one.
PAST_DEPARTURE_GRACE = timedelta(minutes=15)
# Closer than this, origin and destination are the same place.
SAME_PLACE_MILES = 0.5
ROUTE_LETTERS = "ABC"
TOO_LONG_FOR_HEATMAP = "The trip is too long for the weather heatmap, so it is not shown."
NO_WEATHER = WeatherReading(
    wind_mph=None, wind_gust_mph=None, rain_in_per_hr=None, snow_in_per_hr=None
)


@dataclass(frozen=True)
class TripRequest:
    origin: GeoPoint
    destination: GeoPoint
    departure_local: datetime  # wall-clock time at the origin, without a time zone
    load_weight_lb: int
    sample_interval_miles: int


@dataclass(frozen=True)
class PlannedCheckpoint:
    checkpoint: Checkpoint
    weather: WeatherReading | None  # None when the forecast has no data for that hour
    risk: RiskAssessment


@dataclass(frozen=True)
class PlannedRoute:
    route: Route
    summary: RouteRiskSummary  # id, label, miles per level, average risk
    checkpoints: tuple[PlannedCheckpoint, ...]


@dataclass(frozen=True)
class TripPlan:
    time_zone: str  # the origin's, so the front end can show local times
    departure_utc: datetime
    routes: tuple[PlannedRoute, ...]
    recommendation: Recommendation
    heatmap: Heatmap | None  # None when the corridor needs too many cells
    notes: tuple[str, ...]


def _utc_now() -> datetime:
    return datetime.now(UTC)


class TripPlanner:
    """Turns a trip request into routes with checkpoint risk and a recommendation.

    Provider calls for one plan: 1 time zone lookup, 1 to 3 routing requests, and
    one weather request for checkpoints and heatmap cells together. (In production a
    cache answers what it can; Open-Meteo gets the rest, 50 points per HTTP request.)
    """

    def __init__(
        self,
        *,
        geocoding: GeocodingProvider,
        weather: WeatherProvider,
        route_finder: RouteOptionsFinder,
        empty_truck_weight_lb: int,
        evaluator: RiskEvaluator | None = None,
        ranker: RouteRanker | None = None,
        clock: Callable[[], datetime] = _utc_now,
        max_heatmap_cells: int = MAX_HEATMAP_CELLS,
    ) -> None:
        self._geocoding = geocoding
        self._weather = weather
        self._route_finder = route_finder
        self._empty_truck_weight_lb = empty_truck_weight_lb
        self._evaluator = evaluator or RiskEvaluator()
        self._ranker = ranker or RouteRanker()
        self._clock = clock
        self._max_heatmap_cells = max_heatmap_cells

    def plan(self, request: TripRequest) -> TripPlan:
        _check_places_differ(request.origin, request.destination)
        time_zone = self._origin_time_zone(request.origin)
        departure_utc = self._departure_utc(request.departure_local, time_zone)

        # Routing needs the whole truck's weight; the risk rules use the load alone.
        gross_weight_lb = request.load_weight_lb + self._empty_truck_weight_lb
        options = self._route_finder.find(
            request.origin, request.destination, departure_utc, gross_weight_lb
        )
        checkpoints_by_route = [
            sample_route(route, request.sample_interval_miles) for route in options.routes
        ]
        grid = corridor_grid(
            [route.geometry for route in options.routes], max_cells=self._max_heatmap_cells
        )
        forecasts = self._forecasts(
            [c for route in checkpoints_by_route for c in route],
            grid.centers if grid is not None else (),
            departure_utc,
        )

        routes = tuple(
            self._plan_route(index, route, checkpoints, forecasts, request.load_weight_lb)
            for index, (route, checkpoints) in enumerate(
                zip(options.routes, checkpoints_by_route, strict=True)
            )
        )
        recommendation = self._ranker.recommend([route.summary for route in routes])
        heatmap = self._heatmap(grid, forecasts, departure_utc, request.load_weight_lb)
        notes = options.notes if heatmap is not None else (*options.notes, TOO_LONG_FOR_HEATMAP)
        return TripPlan(
            time_zone=time_zone,
            departure_utc=departure_utc,
            routes=routes,
            recommendation=recommendation,
            heatmap=heatmap,
            notes=notes,
        )

    def _origin_time_zone(self, origin: GeoPoint) -> str:
        time_zone = self._geocoding.time_zone_at(origin)
        if time_zone is None:
            raise InvalidInputError(
                "The time zone at the origin could not be found. Choose another origin.",
                field="origin",
            )
        return time_zone

    def _departure_utc(self, departure_local: datetime, time_zone: str) -> datetime:
        try:
            departure_utc = local_to_utc(departure_local, time_zone)
        except NonexistentLocalTimeError as error:
            raise InvalidInputError(str(error), field="departure_local") from error

        now = self._clock()
        if not now - PAST_DEPARTURE_GRACE <= departure_utc <= now + MAX_DEPARTURE_AHEAD:
            zone = ZoneInfo(time_zone)
            earliest = now.astimezone(zone)
            latest = (now + MAX_DEPARTURE_AHEAD).astimezone(zone)
            raise InvalidInputError(
                f"Departure must be between now and {MAX_DEPARTURE_AHEAD.days} days ahead: "
                f"{earliest:%Y-%m-%d %H:%M} to {latest:%Y-%m-%d %H:%M} ({time_zone}).",
                field="departure_local",
            )
        return departure_utc

    def _forecasts(
        self,
        checkpoints: Sequence[Checkpoint],
        cell_centers: Sequence[GeoPoint],
        departure_utc: datetime,
    ) -> dict[GeoPoint, PointForecast]:
        """Weather for checkpoints and heatmap cells, in one set of requests.

        The window covers every checkpoint's ETA and the slider's 48 hours after
        departure: [departure, max(departure + 48 h, last arrival)].
        """
        # Every route starts and ends at the same place, so those points are asked once.
        points = tuple(dict.fromkeys([*(c.point for c in checkpoints), *cell_centers]))
        etas = [checkpoint.eta_utc for checkpoint in checkpoints]
        start_utc = min([departure_utc, *etas])
        end_utc = max([departure_utc + timedelta(hours=HEATMAP_LAST_HOUR), *etas])
        forecasts = self._weather.hourly_forecasts(ForecastRequest(points, start_utc, end_utc))
        return dict(zip(points, forecasts, strict=True))

    def _heatmap(
        self,
        grid: CorridorGrid | None,
        forecasts: dict[GeoPoint, PointForecast],
        departure_utc: datetime,
        load_weight_lb: int,
    ) -> Heatmap | None:
        if grid is None:
            return None
        moments = heatmap_moments(departure_utc)
        # Each hour reads the forecast as a checkpoint does (PointForecast.reading_at).
        cells = tuple(
            HeatmapCell(
                center=center,
                levels=tuple(
                    self._risk(forecasts[center].reading_at(moment), load_weight_lb).level
                    for moment in moments
                ),
            )
            for center in grid.centers
        )
        return Heatmap(start_utc=departure_utc, cell_size_deg=grid.cell_size_deg, cells=cells)

    def _plan_route(
        self,
        index: int,
        route: Route,
        checkpoints: Sequence[Checkpoint],
        forecasts: dict[GeoPoint, PointForecast],
        load_weight_lb: int,
    ) -> PlannedRoute:
        planned = tuple(
            self._plan_checkpoint(checkpoint, forecasts[checkpoint.point], load_weight_lb)
            for checkpoint in checkpoints
        )
        letter = ROUTE_LETTERS[index]
        summary = summarize_route(
            route_id=f"route-{letter.lower()}",
            label=f"Route {letter}",
            distance_miles=route.distance_miles,
            duration_seconds=route.duration_seconds,
            checkpoints=[CheckpointRisk(p.checkpoint.mile, p.risk.level) for p in planned],
        )
        return PlannedRoute(route, summary, planned)

    def _plan_checkpoint(
        self, checkpoint: Checkpoint, forecast: PointForecast, load_weight_lb: int
    ) -> PlannedCheckpoint:
        weather = forecast.reading_at(checkpoint.eta_utc)
        return PlannedCheckpoint(checkpoint, weather, self._risk(weather, load_weight_lb))

    def _risk(self, weather: WeatherReading | None, load_weight_lb: int) -> RiskAssessment:
        # No reading scores as Unknown: every factor is missing.
        return self._evaluator.evaluate(
            weather if weather is not None else NO_WEATHER, load_weight_lb
        )


def _check_places_differ(origin: GeoPoint, destination: GeoPoint) -> None:
    if distance_miles(origin, destination) < SAME_PLACE_MILES:
        raise InvalidInputError("Origin and destination are the same place.", field="destination")
