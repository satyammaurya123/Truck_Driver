import { describe, expect, it } from 'vitest';

import type { PlannedCheckpoint } from '../types';
import {
  describeCheckpoint,
  describeRisk,
  formatAverageRisk,
  formatDuration,
  formatMiles,
  formatPrecipitation,
  formatTimeIn,
  formatWindMph,
  NO_DATA,
} from './format';

const CHECKPOINT: PlannedCheckpoint = {
  mile: 25,
  lat: 40,
  lng: -99.5,
  eta_utc: '2026-12-13T12:28:20Z',
  risk_level: 'high',
  deciding_factor: 'wind',
  missing_factors: [],
  weather: { wind_mph: 38.24, wind_gust_mph: 52, rain_in_per_hr: 0.1, snow_in_per_hr: 0 },
};

describe('number formats', () => {
  it('gives miles with one decimal and a thousands comma', () => {
    expect(formatMiles(1003.44)).toBe('1,003.4 mi');
    expect(formatMiles(0)).toBe('0.0 mi');
  });

  it('gives durations like the back end does', () => {
    expect(formatDuration(55_200)).toBe('15 h 20 min');
    expect(formatDuration(3_900)).toBe('1 h 05 min');
    expect(formatDuration(0)).toBe('0 h 00 min');
  });

  it('rounds to the nearest minute, carrying into the hour', () => {
    expect(formatDuration(3_599)).toBe('1 h 00 min');
  });

  it('keeps one decimal of wind, so a Low 24.6 mph never reads as a Moderate 25', () => {
    expect(formatWindMph(24.6)).toBe('24.6');
    expect(formatWindMph(null)).toBe(NO_DATA);
  });

  it('gives rain and snow with two decimals', () => {
    expect(formatPrecipitation(0.1)).toBe('0.10');
    expect(formatPrecipitation(null)).toBe(NO_DATA);
  });

  it('explains the average risk scale', () => {
    expect(formatAverageRisk(1.254)).toBe('1.25 (1 Low to 4 Severe)');
    expect(formatAverageRisk(null)).toBe(NO_DATA);
  });
});

describe('formatTimeIn', () => {
  it('shows a UTC time on the clock of the zone, with the zone named', () => {
    expect(formatTimeIn('2026-12-13T12:28:20Z', 'America/Chicago')).toBe('Sun, Dec 13, 06:28 CST');
  });

  it('follows daylight saving time', () => {
    expect(formatTimeIn('2026-07-01T12:00:00Z', 'America/Chicago')).toBe('Wed, Jul 1, 07:00 CDT');
  });

  it('falls back to UTC, and says so, for a zone it does not know', () => {
    expect(formatTimeIn('2026-12-13T12:28:20Z', 'Mars/Olympus')).toBe('Sun, Dec 13, 12:28 UTC');
  });
});

describe('describeRisk', () => {
  it('names the cause of a raised level', () => {
    expect(describeRisk(CHECKPOINT)).toBe('High, from wind');
  });

  it('calls a load rule what it is: wind with a heavy load', () => {
    expect(describeRisk({ ...CHECKPOINT, risk_level: 'no_travel', deciding_factor: 'load' })).toBe(
      'No Travel, from wind and load weight',
    );
  });

  it('gives no cause for Low or Unknown', () => {
    expect(describeRisk({ ...CHECKPOINT, risk_level: 'low' })).toBe('Low');
    expect(describeRisk({ ...CHECKPOINT, risk_level: 'unknown', deciding_factor: null })).toBe(
      'Unknown',
    );
  });
});

describe('describeCheckpoint', () => {
  it('lists the ETA, the risk and the weather with units', () => {
    expect(describeCheckpoint(CHECKPOINT, 'America/Chicago')).toEqual([
      { label: 'ETA', value: 'Sun, Dec 13, 06:28 CST' },
      { label: 'Risk', value: 'High, from wind' },
      { label: 'Wind', value: '38.2 mph, gusts 52.0 mph' },
      { label: 'Rain', value: '0.10 in/hr' },
      { label: 'Snow', value: '0.00 in/hr' },
    ]);
  });

  it('says what is missing when the forecast had no data', () => {
    const rows = describeCheckpoint(
      {
        ...CHECKPOINT,
        risk_level: 'unknown',
        deciding_factor: null,
        missing_factors: ['wind', 'rain', 'snow'],
        weather: null,
      },
      'America/Chicago',
    );

    expect(rows.slice(2)).toEqual([
      { label: 'Wind', value: NO_DATA },
      { label: 'Rain', value: NO_DATA },
      { label: 'Snow', value: NO_DATA },
      { label: 'Missing data', value: 'wind, rain, snow' },
    ]);
  });
});
