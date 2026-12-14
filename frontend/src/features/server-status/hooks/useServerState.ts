import { useQuery } from '@tanstack/react-query';
import { useRef } from 'react';

import { HEALTH_RETRY_DELAY_MS } from '../config';
import { checkHealth } from '../lib/healthApi';
import { type ServerState, serverState, shouldKeepWaking } from '../lib/serverState';

/**
 * Checks the back end once when the page opens, and keeps checking while it starts.
 *
 * Render's free server sleeps after 15 minutes without requests and takes about a minute
 * to wake. Asking at once wakes it while the driver types the trip.
 */
export function useServerState(): ServerState {
  // Set by the first check, read only by the retry rule: neither runs during rendering.
  const firstCheckAt = useRef<number | null>(null);
  const health = useQuery({
    queryKey: ['server-health'],
    queryFn: ({ signal }) => {
      firstCheckAt.current ??= Date.now();
      return checkHealth(signal);
    },
    retry: () => shouldKeepWaking(firstCheckAt.current, Date.now()),
    retryDelay: HEALTH_RETRY_DELAY_MS,
    // Once per visit: after that, searches and plans keep the server awake.
    staleTime: Infinity,
  });
  return serverState(health);
}
