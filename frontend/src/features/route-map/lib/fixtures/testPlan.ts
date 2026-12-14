import {
  RISK_LEVELS,
  type Heatmap,
  type PlannedCheckpoint,
  type PlannedRoute,
  type RiskLevel,
  type TripPlan,
} from '@/features/trip-planner';

/**
 * A small two-route plan for the map's tests. Route A runs east along latitude 40,
 * Route B along latitude 41 and further east, with a Severe checkpoint. Its heatmap has
 * two half-degree cells.
 */

/** Hours 0 to 48 after departure. */
const HEATMAP_HOUR_COUNT = 49;

/** Positions in `RISK_LEVELS`, as the answer sends them. */
const LOW = RISK_LEVELS.indexOf('low');
const MODERATE = RISK_LEVELS.indexOf('moderate');
const SEVERE = RISK_LEVELS.indexOf('severe');
const UNKNOWN = RISK_LEVELS.indexOf('unknown');

/** A cell's levels: `before` until `changeHour`, then `after`. */
function hoursChangingAt(changeHour: number, before: number, after: number): number[] {
  return Array.from({ length: HEATMAP_HOUR_COUNT }, (_, hour) =>
    hour < changeHour ? before : after,
  );
}

export function twoCellHeatmap(): Heatmap {
  return {
    start_utc: '2026-12-13T12:00:00Z',
    hour_count: HEATMAP_HOUR_COUNT,
    cell_size_deg: 0.5,
    levels: [...RISK_LEVELS],
    cells: [
      // Low for a day, then Severe.
      { lat: 40.25, lng: -99.75, hours: hoursChangingAt(24, LOW, SEVERE) },
      // Moderate, then past the end of the forecast from hour 40.
      { lat: 40.75, lng: -99.25, hours: hoursChangingAt(40, MODERATE, UNKNOWN) },
    ],
  };
}

function checkpoint(mile: number, lng: number, lat: number, level: RiskLevel): PlannedCheckpoint {
  return {
    mile,
    lat,
    lng,
    eta_utc: '2026-12-13T12:00:00Z',
    risk_level: level,
    deciding_factor: level === 'low' ? null : 'wind',
    missing_factors: [],
    weather: { wind_mph: 10, wind_gust_mph: 15, rain_in_per_hr: 0, snow_in_per_hr: 0 },
  };
}

function route(id: string, label: string, lat: number, eastLng: number, levels: RiskLevel[]) {
  const route: PlannedRoute = {
    id,
    label,
    distance_miles: 50,
    duration_seconds: 3600,
    departure_utc: '2026-12-13T12:00:00Z',
    arrival_utc: '2026-12-13T13:00:00Z',
    miles_by_level: { low: 50, moderate: 0, high: 0, severe: 0, no_travel: 0, unknown: 0 },
    average_risk: 1,
    has_no_travel: false,
    warnings: [],
    geometry: [
      [-100, lat],
      [eastLng, lat],
    ],
    checkpoints: levels.map((level, index) =>
      checkpoint(index * 25, -100 + index * 0.5, lat, level),
    ),
  };
  return route;
}

export function twoRoutePlan(): TripPlan {
  return {
    time_zone: 'America/Chicago',
    departure_utc: '2026-12-13T12:00:00Z',
    routes: [
      route('route-a', 'Route A', 40, -99, ['low', 'low', 'moderate']),
      route('route-b', 'Route B', 41, -98.5, ['low', 'severe', 'low']),
    ],
    recommended_route_id: 'route-a',
    recommendation_reason: 'Route A has the fewest Severe miles.',
    ranked_route_ids: ['route-a', 'route-b'],
    heatmap: twoCellHeatmap(),
    notes: [],
  };
}
