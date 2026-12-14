import { QueryClient } from '@tanstack/react-query';

import { ApiError } from '@/shared/api';

/**
 * The browser retries a query once, and only when no answer arrived. The back end
 * already retries HERE and Open-Meteo with backoff, so retrying an error answer here
 * would multiply calls to them and only delay the message.
 */
const MAX_NETWORK_RETRIES = 1;

/** TanStack Query's retry rule. `failureCount` is 0 after the first failure. */
export function shouldRetry(failureCount: number, error: Error): boolean {
  return failureCount < MAX_NETWORK_RETRIES && error instanceof ApiError && error.isNetworkFailure;
}

export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        retry: shouldRetry,
        // A refetch costs provider calls, and nothing here must refresh when the tab
        // regains focus. Mutations (the trip plan) never retry by default.
        refetchOnWindowFocus: false,
      },
    },
  });
}
