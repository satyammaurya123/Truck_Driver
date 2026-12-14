import * as z from 'zod/mini';

/**
 * The shape of the back end's answers, checked when they arrive (see ApiClient).
 * Field names stay as the API sends them, so one name can be searched across the
 * back end and the front end. Source: backend/apps/trips/api/serializers.py.
 */

/** From safest to worst, then "unknown" (weather data was missing). */
export const RISK_LEVELS = ['low', 'moderate', 'high', 'severe', 'no_travel', 'unknown'] as const;
export const RISK_FACTORS = ['wind', 'rain', 'snow', 'load'] as const;

const riskLevelSchema = z.enum(RISK_LEVELS);
const riskFactorSchema = z.enum(RISK_FACTORS);

/** A time in UTC, such as 2026-12-13T12:00:00Z. */
const utcTimeSchema = z.iso.datetime();

/** [lng, lat]: the order GeoJSON and MapLibre use. */
const lngLatSchema = z.tuple([z.number(), z.number()]);

/** Each value is null when the forecast gave none. */
const weatherSchema = z.object({
  wind_mph: z.nullable(z.number()),
  wind_gust_mph: z.nullable(z.number()),
  rain_in_per_hr: z.nullable(z.number()),
  snow_in_per_hr: z.nullable(z.number()),
});

const checkpointSchema = z.object({
  mile: z.number(),
  lat: z.number(),
  lng: z.number(),
  eta_utc: utcTimeSchema,
  risk_level: riskLevelSchema,
  deciding_factor: z.nullable(riskFactorSchema),
  missing_factors: z.array(riskFactorSchema),
  weather: z.nullable(weatherSchema), // null when the forecast has no data for that hour
});

const routeSchema = z.object({
  id: z.string(),
  label: z.string(),
  distance_miles: z.number(),
  duration_seconds: z.int(),
  departure_utc: utcTimeSchema,
  arrival_utc: utcTimeSchema,
  // With an enum key, Zod requires every level: the back end always sends all six.
  miles_by_level: z.record(riskLevelSchema, z.number()),
  average_risk: z.nullable(z.number()), // null when no checkpoint had weather
  has_no_travel: z.boolean(),
  warnings: z.array(z.string()),
  geometry: z.array(lngLatSchema),
  checkpoints: z.array(checkpointSchema),
});

/** One square cell of the corridor: its center, and one level index per hour. */
const heatmapCellSchema = z.object({
  lat: z.number(),
  lng: z.number(),
  hours: z.array(z.int()), // index into the heatmap's levels; hour 0 first
});

/** Risk along the trip corridor, for each hour from departure (hour 0) to hour 48. */
const heatmapSchema = z.object({
  start_utc: utcTimeSchema, // hour 0: the departure
  hour_count: z.int(), // 49
  cell_size_deg: z.number(), // 0.25, 0.5 or 1.0
  levels: z.array(riskLevelSchema), // the back end's order; hours point into it
  cells: z.array(heatmapCellSchema),
});

/** POST /api/trips/plan */
export const tripPlanSchema = z.object({
  time_zone: z.string(), // the origin's IANA zone, such as America/Chicago
  departure_utc: utcTimeSchema,
  routes: z.array(routeSchema),
  recommended_route_id: z.nullable(z.string()), // null when every route has No Travel
  recommendation_reason: z.string(),
  ranked_route_ids: z.array(z.string()),
  heatmap: z.nullable(heatmapSchema), // null when the trip is too long for it
  notes: z.array(z.string()),
});

/** GET /api/geocode?q= */
export const placeSearchSchema = z.object({
  places: z.array(
    z.object({
      label: z.string(),
      lat: z.number(),
      lng: z.number(),
      time_zone: z.nullable(z.string()), // IANA name; null when HERE gave none
    }),
  ),
});
