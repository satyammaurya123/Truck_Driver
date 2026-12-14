import { formatTimeIn } from '@/features/trip-planner';

const MILLISECONDS_PER_HOUR = 60 * 60 * 1000;

/**
 * The slider's text for an hour: the clock time in the trip's zone, then the hours since
 * departure, such as "Mon, Dec 14, 11:00 CST (+5 h)". Hour 0 is the departure itself.
 *
 * Hours are real hours, so on a daylight-saving night the clock may jump: "+3 h" after
 * 00:00 CST is 04:00 CDT.
 */
export function formatHourLabel(startUtc: string, hour: number, timeZone: string): string {
  const momentUtc = new Date(Date.parse(startUtc) + hour * MILLISECONDS_PER_HOUR).toISOString();
  return `${formatTimeIn(momentUtc, timeZone)} (+${String(hour)} h)`;
}
