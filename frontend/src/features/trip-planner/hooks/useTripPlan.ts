import { useMutation } from '@tanstack/react-query';

import { planTrip } from '../lib/tripApi';
import type { TripPlan, TripRequest } from '../types';

export interface TripPlanState {
  plan: TripPlan | null;
  isPlanning: boolean;
  error: Error | null;
  submit: (request: TripRequest) => void;
  /** Hides the last error once the driver starts fixing the form. */
  dismissError: () => void;
}

/**
 * Plans a trip on the back end. A mutation, not a query: each plan is an action the
 * driver starts, so it should never run again by itself or be served from a cache.
 */
export function useTripPlan(): TripPlanState {
  const mutation = useMutation({ mutationFn: (request: TripRequest) => planTrip(request) });

  return {
    plan: mutation.data ?? null,
    isPlanning: mutation.isPending,
    error: mutation.error,
    submit: mutation.mutate,
    dismissError: () => {
      // reset() also clears the plan, so only after a failure, when there is none.
      if (mutation.isError) {
        mutation.reset();
      }
    },
  };
}
