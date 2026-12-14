/**
 * Wall-clock times in a given time zone, in the format <input type="datetime-local">
 * uses: YYYY-MM-DDTHH:MM. The departure is the local time at the origin, which may
 * differ from the browser's own zone.
 */

const MS_PER_MINUTE = 60_000;
const MS_PER_HOUR = 60 * MS_PER_MINUTE;
const MS_PER_DAY = 24 * MS_PER_HOUR;

/** Earliest and latest departure the back end accepts, as local times at the origin. */
export interface DepartureWindow {
  earliest: string;
  latest: string;
}

/**
 * The instant as a local time in the zone. With no zone, or one this browser does not
 * know, the browser's own zone is used.
 */
export function formatLocalDateTime(instant: Date, timeZone?: string | null): string {
  const parts = localParts(instant, timeZone ?? undefined);
  return `${parts.year}-${parts.month}-${parts.day}T${parts.hour}:${parts.minute}`;
}

/** The next full hour, such as 07:00 when it is 06:20. US zones are whole hours from UTC. */
export function nextFullHour(now: Date): Date {
  return new Date(Math.ceil(now.getTime() / MS_PER_HOUR) * MS_PER_HOUR);
}

/** The departure the form starts with: the next full hour at the origin. */
export function defaultDeparture(now: Date, timeZone?: string | null): string {
  return formatLocalDateTime(nextFullHour(now), timeZone);
}

export function departureWindow(
  now: Date,
  timeZone: string | null | undefined,
  pastGraceMinutes: number,
  maxAheadDays: number,
): DepartureWindow {
  return {
    earliest: formatLocalDateTime(
      new Date(now.getTime() - pastGraceMinutes * MS_PER_MINUTE),
      timeZone,
    ),
    latest: formatLocalDateTime(new Date(now.getTime() + maxAheadDays * MS_PER_DAY), timeZone),
  };
}

type LocalParts = Record<'year' | 'month' | 'day' | 'hour' | 'minute', string>;

function localParts(instant: Date, timeZone: string | undefined): LocalParts {
  let formatter: Intl.DateTimeFormat;
  try {
    formatter = new Intl.DateTimeFormat('en-US', {
      timeZone,
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      hourCycle: 'h23', // 00 to 23; some engines print midnight as 24 otherwise
    });
  } catch {
    // An unknown zone name throws a RangeError. The browser's zone is a usable guess,
    // and the back end checks the real time anyway.
    return localParts(instant, undefined);
  }
  const parts: LocalParts = { year: '', month: '', day: '', hour: '', minute: '' };
  for (const { type, value } of formatter.formatToParts(instant)) {
    if (
      type === 'year' ||
      type === 'month' ||
      type === 'day' ||
      type === 'hour' ||
      type === 'minute'
    ) {
      parts[type] = value;
    }
  }
  return parts;
}
