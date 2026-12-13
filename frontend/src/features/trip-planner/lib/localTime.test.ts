import { describe, expect, it } from 'vitest';

import { defaultDeparture, departureWindow, formatLocalDateTime, nextFullHour } from './localTime';

const CHICAGO = 'America/Chicago';

describe('formatLocalDateTime', () => {
  it('gives the wall-clock time in the zone', () => {
    expect(formatLocalDateTime(new Date('2026-12-13T12:00:00Z'), CHICAGO)).toBe('2026-12-13T06:00');
  });

  it('follows daylight saving time', () => {
    expect(formatLocalDateTime(new Date('2026-07-01T12:00:00Z'), CHICAGO)).toBe('2026-07-01T07:00');
  });

  it('writes midnight as 00, not 24', () => {
    expect(formatLocalDateTime(new Date('2026-12-13T06:00:00Z'), CHICAGO)).toBe('2026-12-13T00:00');
  });

  it("uses the browser's zone for a zone it does not know", () => {
    const instant = new Date('2026-12-13T12:00:00Z');

    expect(formatLocalDateTime(instant, 'Mars/Olympus_Mons')).toBe(formatLocalDateTime(instant));
  });
});

describe('nextFullHour', () => {
  it('rounds up to the next hour', () => {
    expect(nextFullHour(new Date('2026-12-13T12:20:00Z'))).toEqual(
      new Date('2026-12-13T13:00:00Z'),
    );
  });

  it('keeps a time that is already on the hour', () => {
    expect(nextFullHour(new Date('2026-12-13T12:00:00Z'))).toEqual(
      new Date('2026-12-13T12:00:00Z'),
    );
  });
});

describe('defaultDeparture', () => {
  it("is the next full hour at the origin, not in the browser's zone", () => {
    expect(defaultDeparture(new Date('2026-12-13T12:20:00Z'), CHICAGO)).toBe('2026-12-13T07:00');
  });
});

describe('departureWindow', () => {
  it('runs from the grace period ago to the days ahead, in local time', () => {
    const window = departureWindow(new Date('2026-12-13T12:00:00Z'), CHICAGO, 15, 7);

    expect(window).toEqual({ earliest: '2026-12-13T05:45', latest: '2026-12-20T06:00' });
  });

  it('ends an hour later on the clock when daylight saving time starts in between', () => {
    // Clocks in Chicago go forward on 8 March 2026.
    const window = departureWindow(new Date('2026-03-05T18:00:00Z'), CHICAGO, 15, 7);

    expect(window).toEqual({ earliest: '2026-03-05T11:45', latest: '2026-03-12T13:00' });
  });
});
