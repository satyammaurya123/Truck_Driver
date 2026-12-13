import type { PlannedCheckpoint, PlannedRoute, RiskLevel, TripPlan } from '@/features/trip-planner';

/**
 * A small two-route plan for the map's tests. Route A runs east along latitude 40,
 * Route B along latitude 41 and further east, with a Severe checkpoint.
 */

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
    notes: [],
  };
}
