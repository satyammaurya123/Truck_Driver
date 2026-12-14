import { WAKE_GIVE_UP_MS } from '../config';

/**
 * - `checking`: the first health check is on its way.
 * - `waking`: a check failed, and the page keeps asking while the server starts.
 * - `ready`: the server answered.
 * - `unreachable`: no answer before the page gave up.
 */
export type ServerState = 'checking' | 'waking' | 'ready' | 'unreachable';

/** The parts of a TanStack Query result that decide the state. */
interface HealthQuery {
  status: 'pending' | 'error' | 'success';
  failureCount: number;
}

export function serverState({ status, failureCount }: HealthQuery): ServerState {
  if (status === 'success') {
    return 'ready';
  }
  if (status === 'error') {
    return 'unreachable';
  }
  return failureCount === 0 ? 'checking' : 'waking';
}

/**
 * Whether to check again after a failure: until `WAKE_GIVE_UP_MS` after the first check.
 * Counting time, not tries: while the server sleeps, a try may fail at once or only when
 * its time limit passes.
 */
export function shouldKeepWaking(firstCheckAtMs: number | null, nowMs: number): boolean {
  return firstCheckAtMs === null || nowMs - firstCheckAtMs < WAKE_GIVE_UP_MS;
}

/** The line shown to the driver. Empty while all is well, so nothing flashes. */
export function serverStatusText(state: ServerState): string {
  switch (state) {
    case 'waking':
      return 'Connecting to the server. After a quiet spell the free host takes about a minute to start.';
    case 'unreachable':
      return 'The server did not answer. Reload the page to try again.';
    case 'checking':
    case 'ready':
      return '';
  }
}
