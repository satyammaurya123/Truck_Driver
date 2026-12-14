import type { FeatureCollection, LineString, Point } from 'geojson';
import type { LngLatBoundsLike } from 'maplibre-gl';

import type { RiskLevel, TripPlan } from '@/features/trip-planner';

/**
 * Turns a plan into GeoJSON, the format MapLibre draws. Features carry only what the
 * map's styles and clicks need; the full checkpoint is looked up in the plan on a click.
 */

/** What each route line carries. */
export interface RouteProperties {
  routeId: string;
}

/** What each checkpoint dot carries. */
export interface CheckpointProperties {
  routeId: string;
  /** Position in the route's checkpoint list. */
  checkpointIndex: number;
  riskLevel: RiskLevel;
  /** Higher is drawn on top, so a dangerous dot is never hidden under a safe one. */
  drawOrder: number;
}

export type RouteCollection = FeatureCollection<LineString, RouteProperties>;
export type CheckpointCollection = FeatureCollection<Point, CheckpointProperties>;

/** Unknown sits just above Low: missing weather matters, but less than known danger. */
const DRAW_ORDER: Record<RiskLevel, number> = {
  low: 0,
  unknown: 1,
  moderate: 2,
  high: 3,
  severe: 4,
  no_travel: 5,
};

export function routeFeatures(plan: TripPlan | null): RouteCollection {
  return {
    type: 'FeatureCollection',
    features: (plan?.routes ?? []).map((route) => ({
      type: 'Feature',
      geometry: { type: 'LineString', coordinates: route.geometry },
      properties: { routeId: route.id },
    })),
  };
}

export function checkpointFeatures(plan: TripPlan | null): CheckpointCollection {
  return {
    type: 'FeatureCollection',
    features: (plan?.routes ?? []).flatMap((route) =>
      route.checkpoints.map((checkpoint, checkpointIndex) => ({
        type: 'Feature',
        geometry: { type: 'Point', coordinates: [checkpoint.lng, checkpoint.lat] },
        properties: {
          routeId: route.id,
          checkpointIndex,
          riskLevel: checkpoint.risk_level,
          drawOrder: DRAW_ORDER[checkpoint.risk_level],
        },
      })),
    ),
  };
}

/** The box around every route, as [[west, south], [east, north]]. Null when there are no lines. */
export function planBounds(plan: TripPlan): LngLatBoundsLike | null {
  let west = Infinity;
  let south = Infinity;
  let east = -Infinity;
  let north = -Infinity;
  for (const route of plan.routes) {
    for (const [lng, lat] of route.geometry) {
      west = Math.min(west, lng);
      east = Math.max(east, lng);
      south = Math.min(south, lat);
      north = Math.max(north, lat);
    }
  }
  return west === Infinity
    ? null
    : [
        [west, south],
        [east, north],
      ];
}
