import { useCallback, useState } from 'react';

import { defaultRouteId } from '../lib/routeOrder';
import type { TripPlan } from '../types';

export interface RouteSelection {
  /** The route highlighted on the map and in the summaries. Null when there is no plan. */
  selectedRouteId: string | null;
  selectRoute: (routeId: string) => void;
}

interface Choice {
  plan: TripPlan;
  routeId: string;
}

/**
 * Which route is selected. It starts on the recommended route, and a new plan starts
 * over. The driver's choice is stored with the plan it was made for, so it is dropped
 * with that plan without an effect that resets it.
 */
export function useRouteSelection(plan: TripPlan | null): RouteSelection {
  const [choice, setChoice] = useState<Choice | null>(null);

  const selectRoute = useCallback(
    (routeId: string) => {
      // Ignores an id that is not in this plan, such as a click that raced a new plan.
      if (plan?.routes.some((route) => route.id === routeId)) {
        setChoice({ plan, routeId });
      }
    },
    [plan],
  );

  let selectedRouteId: string | null = null;
  if (plan !== null) {
    selectedRouteId = choice?.plan === plan ? choice.routeId : defaultRouteId(plan);
  }
  return { selectedRouteId, selectRoute };
}
