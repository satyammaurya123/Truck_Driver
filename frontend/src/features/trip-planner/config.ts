/** The brief's sampling choices, in miles. The back end accepts only these. */
export const SAMPLE_INTERVALS_MILES = [10, 25, 50] as const;
export const DEFAULT_SAMPLE_INTERVAL_MILES = 25;

/**
 * A plan makes several HERE and Open-Meteo calls; a real one took about 3 seconds.
 * The limit leaves room for the back end's own retries before the browser gives up.
 */
export const PLAN_TIMEOUT_MS = 60_000;

// The form checks the same limits as the back end, so most mistakes show at once.
// The back end stays the judge: backend/apps/trips/api/serializers.py and
// services/trip_planner.py.
export const MIN_LOAD_WEIGHT_LB = 1;
export const MAX_LOAD_WEIGHT_LB = 60_000;
/** Time to fill in the form: a departure this far in the past is still accepted. */
export const PAST_DEPARTURE_GRACE_MINUTES = 15;
export const MAX_DEPARTURE_AHEAD_DAYS = 7;

/** Address search: the back end needs 2 to 100 characters. */
export const MIN_SEARCH_CHARS = 2;
export const MAX_SEARCH_CHARS = 100;
/** Wait this long after the last key press before searching, so one word is one call. */
export const SEARCH_DEBOUNCE_MS = 300;
