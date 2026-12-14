import { describe, expect, it } from 'vitest';

import { formatHourLabel } from './hourLabel';

const DEPARTURE_UTC = '2026-12-14T12:00:00Z'; // 06:00 in Chicago
const CHICAGO = 'America/Chicago';

describe('formatHourLabel', () => {
  it('is the departure time at hour 0', () => {
    expect(formatHourLabel(DEPARTURE_UTC, 0, CHICAGO)).toBe('Mon, Dec 14, 06:00 CST (+0 h)');
  });

  it('adds the hours to the departure, in the trip zone', () => {
    expect(formatHourLabel(DEPARTURE_UTC, 5, CHICAGO)).toBe('Mon, Dec 14, 11:00 CST (+5 h)');
  });

  it('reaches two days after departure at hour 48', () => {
    expect(formatHourLabel(DEPARTURE_UTC, 48, CHICAGO)).toBe('Wed, Dec 16, 06:00 CST (+48 h)');
  });

  it('counts real hours over a daylight-saving change', () => {
    // 00:00 CST on 14 Mar 2027; at 02:00 the clocks jump to 03:00 CDT.
    expect(formatHourLabel('2027-03-14T06:00:00Z', 3, CHICAGO)).toBe(
      'Sun, Mar 14, 04:00 CDT (+3 h)',
    );
  });
});
