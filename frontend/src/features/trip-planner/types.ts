import type * as z from 'zod/mini';

import type { SAMPLE_INTERVALS_MILES } from './config';
import type { placeSearchSchema, RISK_FACTORS, RISK_LEVELS, tripPlanSchema } from './lib/schemas';

// Answer types come from the schemas, so a type and its runtime check never disagree.
export type TripPlan = z.infer<typeof tripPlanSchema>;
export type PlannedRoute = TripPlan['routes'][number];
export type PlannedCheckpoint = PlannedRoute['checkpoints'][number];
export type Heatmap = NonNullable<TripPlan['heatmap']>;
export type HeatmapCell = Heatmap['cells'][number];
export type RiskLevel = (typeof RISK_LEVELS)[number];
export type RiskFactor = (typeof RISK_FACTORS)[number];
export type Place = z.infer<typeof placeSearchSchema>['places'][number];

export type SampleIntervalMiles = (typeof SAMPLE_INTERVALS_MILES)[number];

/** A place as the plan endpoint takes it. */
export type PlacePoint = Pick<Place, 'label' | 'lat' | 'lng'>;

/** The body of POST /api/trips/plan. */
export interface TripRequest {
  origin: PlacePoint;
  destination: PlacePoint;
  /** Local time at the origin, YYYY-MM-DDTHH:MM, as <input type="datetime-local"> gives it. */
  departure_local: string;
  load_weight_lb: number;
  sample_interval_miles: SampleIntervalMiles;
}
