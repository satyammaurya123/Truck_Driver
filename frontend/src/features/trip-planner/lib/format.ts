import type { PlannedCheckpoint, RiskFactor, RiskLevel } from '../types';

/**
 * Text for the plan's numbers, shared by the route summaries and the map's popups, so a
 * value reads the same everywhere.
 */

/** The brief's names for the risk levels. */
export const RISK_LABELS: Record<RiskLevel, string> = {
  low: 'Low',
  moderate: 'Moderate',
  high: 'High',
  severe: 'Severe',
  no_travel: 'No Travel',
  unknown: 'Unknown',
};

const FACTOR_NAMES: Record<RiskFactor, string> = {
  wind: 'wind',
  rain: 'rain',
  snow: 'snow',
  load: 'load weight',
};

/** Shown in place of a value the forecast did not give. */
export const NO_DATA = 'no data';

/** One line of a detail list, such as "Wind: 12.0 mph". */
export interface DetailRow {
  label: string;
  value: string;
}

const SECONDS_PER_MINUTE = 60;
const MINUTES_PER_HOUR = 60;

const ONE_DECIMAL = new Intl.NumberFormat('en-US', {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});
const TWO_DECIMALS = new Intl.NumberFormat('en-US', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

/** 1003.44 -> "1,003.4 mi" */
export function formatMiles(miles: number): string {
  return `${ONE_DECIMAL.format(miles)} mi`;
}

/** 55,200 seconds -> "15 h 20 min", the format of the back end's recommendation reasons. */
export function formatDuration(seconds: number): string {
  const totalMinutes = Math.round(seconds / SECONDS_PER_MINUTE);
  const hours = Math.floor(totalMinutes / MINUTES_PER_HOUR);
  const minutes = totalMinutes % MINUTES_PER_HOUR;
  return `${String(hours)} h ${String(minutes).padStart(2, '0')} min`;
}

/** Wind in mph with one decimal, so 24.6 (Low) never reads as 25 (Moderate). */
export function formatWindMph(mph: number | null): string {
  return mph === null ? NO_DATA : ONE_DECIMAL.format(mph);
}

/** Rain or snow in inches per hour with two decimals, the precision of the thresholds. */
export function formatPrecipitation(inchesPerHour: number | null): string {
  return inchesPerHour === null ? NO_DATA : TWO_DECIMALS.format(inchesPerHour);
}

/** The distance-weighted average of the brief's scores, 1 (Low) to 4 (Severe). */
export function formatAverageRisk(averageRisk: number | null): string {
  return averageRisk === null ? NO_DATA : `${TWO_DECIMALS.format(averageRisk)} (1 Low to 4 Severe)`;
}

// Building a date formatter is slow next to using one, and a table formats many times.
const timeFormats = new Map<string, Intl.DateTimeFormat>();

/**
 * A UTC time as the clock reads in the zone, such as "Sun, Dec 13, 06:28 CST". The plan
 * shows every time in the origin's zone, the zone the departure was entered in.
 */
export function formatTimeIn(utc: string, timeZone: string): string {
  let format = timeFormats.get(timeZone);
  if (format === undefined) {
    format = makeTimeFormat(timeZone);
    timeFormats.set(timeZone, format);
  }
  return format.format(new Date(utc));
}

function makeTimeFormat(timeZone: string): Intl.DateTimeFormat {
  const options: Intl.DateTimeFormatOptions = {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
    timeZoneName: 'short',
  };
  try {
    return new Intl.DateTimeFormat('en-US', { ...options, timeZone });
  } catch (error) {
    if (!(error instanceof RangeError)) {
      throw error;
    }
    // A zone this browser does not know: UTC, which the zone name in the text shows.
    return new Intl.DateTimeFormat('en-US', { ...options, timeZone: 'UTC' });
  }
}

/** "Low", "High, from wind", "No Travel, from wind and load weight", "Unknown". */
export function describeRisk(checkpoint: PlannedCheckpoint): string {
  const label = RISK_LABELS[checkpoint.risk_level];
  const factor = checkpoint.deciding_factor;
  // Low needs no cause, and Unknown has none.
  if (factor === null || checkpoint.risk_level === 'low' || checkpoint.risk_level === 'unknown') {
    return label;
  }
  // The load rules raise the level only for strong wind, so "load" always means both.
  const cause = factor === 'load' ? 'wind and load weight' : FACTOR_NAMES[factor];
  return `${label}, from ${cause}`;
}

/** What a checkpoint's popup lists: when the truck is there, the risk and the weather. */
export function describeCheckpoint(checkpoint: PlannedCheckpoint, timeZone: string): DetailRow[] {
  const weather = checkpoint.weather;
  const rows: DetailRow[] = [
    { label: 'ETA', value: formatTimeIn(checkpoint.eta_utc, timeZone) },
    { label: 'Risk', value: describeRisk(checkpoint) },
    {
      label: 'Wind',
      value:
        weather === null
          ? NO_DATA
          : `${withUnit(formatWindMph(weather.wind_mph), 'mph')}, gusts ${withUnit(
              formatWindMph(weather.wind_gust_mph),
              'mph',
            )}`,
    },
    {
      label: 'Rain',
      value: withUnit(formatPrecipitation(weather?.rain_in_per_hr ?? null), 'in/hr'),
    },
    {
      label: 'Snow',
      value: withUnit(formatPrecipitation(weather?.snow_in_per_hr ?? null), 'in/hr'),
    },
  ];
  if (checkpoint.missing_factors.length > 0) {
    rows.push({
      label: 'Missing data',
      value: checkpoint.missing_factors.map((factor) => FACTOR_NAMES[factor]).join(', '),
    });
  }
  return rows;
}

function withUnit(value: string, unit: string): string {
  return value === NO_DATA ? NO_DATA : `${value} ${unit}`;
}
