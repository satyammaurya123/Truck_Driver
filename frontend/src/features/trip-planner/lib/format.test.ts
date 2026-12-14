import { describe, expect, it } from 'vitest';

import type { PlannedCheckpoint, PlannedRoute } from '../types';
import { oneRoutePlan } from './fixtures/plans';
import {
  describeCheckpoint,
  describeRisk,
  formatArrival,
  formatAverageRisk,
  formatCheckpointEta,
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

describe('formatCheckpointEta', () => {
  const ORIGIN_CENTRAL = 'America/Chicago';
  // I-20 at Marshall, Texas: about mile 150 of Dallas to Atlanta.
  const NEAR_DALLAS = { lat: 32.5449, lng: -94.3674 };
  const ATLANTA = { lat: 33.749, lng: -84.388 };
  const CHICAGO = { lat: 41.8781, lng: -87.6298 };
  const DENVER = { lat: 39.7392, lng: -104.9903 };

  it('keeps Central time while the truck is still in Texas', () => {
    const checkpoint = { ...CHECKPOINT, ...NEAR_DALLAS, eta_utc: '2026-12-14T12:08:00Z' };
    expect(formatCheckpointEta(checkpoint, ORIGIN_CENTRAL)).toBe('Mon, Dec 14, 06:08 CST');
  });

  it("shows Eastern time near Atlanta, an hour ahead of the origin's clock", () => {
    const etaUtc = '2026-12-14T21:48:00Z';
    const checkpoint = { ...CHECKPOINT, ...ATLANTA, eta_utc: etaUtc };

    expect(formatTimeIn(etaUtc, ORIGIN_CENTRAL)).toBe('Mon, Dec 14, 15:48 CST');
    expect(formatCheckpointEta(checkpoint, ORIGIN_CENTRAL)).toBe('Mon, Dec 14, 16:48 EST');
  });

  it('shows Central time at Chicago and Mountain time at Denver', () => {
    const atChicago = { ...CHECKPOINT, ...CHICAGO, eta_utc: '2026-12-14T10:00:00Z' };
    const atDenver = { ...CHECKPOINT, ...DENVER, eta_utc: '2026-12-15T00:30:00Z' };

    expect(formatCheckpointEta(atChicago, ORIGIN_CENTRAL)).toBe('Mon, Dec 14, 04:00 CST');
    expect(formatCheckpointEta(atDenver, ORIGIN_CENTRAL)).toBe('Mon, Dec 14, 17:30 MST');
  });

  it("falls back to the origin's zone for a position off the globe", () => {
    expect(formatCheckpointEta({ ...CHECKPOINT, lat: 95 }, ORIGIN_CENTRAL)).toBe(
      'Sun, Dec 13, 06:28 CST',
    );
  });
});

describe('formatArrival', () => {
  /** The recorded route, driven between two [lng, lat] points and arriving at the time. */
  function routeBetween(
    origin: [number, number],
    destination: [number, number],
    arrivalUtc: string,
  ): PlannedRoute {
    const [route] = oneRoutePlan().routes;
    if (route === undefined) {
      throw new Error('The recorded plan has no route.');
    }
    return { ...route, geometry: [origin, destination], arrival_utc: arrivalUtc };
  }

  it('shows the arrival on the clock at the destination: EST at Atlanta, MST at Denver', () => {
    const dallasToAtlanta = routeBetween(
      [-96.797, 32.7767],
      [-84.388, 33.749],
      '2026-12-14T21:48:00Z',
    );
    const chicagoToDenver = routeBetween(
      [-87.6298, 41.8781],
      [-104.9903, 39.7392],
      '2026-12-15T00:30:00Z',
    );

    expect(formatArrival(dallasToAtlanta, 'America/Chicago')).toBe('Mon, Dec 14, 16:48 EST');
    expect(formatArrival(chicagoToDenver, 'America/Chicago')).toBe('Mon, Dec 14, 17:30 MST');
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

  it("gives the ETA on the checkpoint's own clock, not the origin's", () => {
    const atAtlanta = { ...CHECKPOINT, lat: 33.749, lng: -84.388, eta_utc: '2026-12-14T21:48:00Z' };
    expect(describeCheckpoint(atAtlanta, 'America/Chicago')[0]).toEqual({
      label: 'ETA',
      value: 'Mon, Dec 14, 16:48 EST',
    });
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
