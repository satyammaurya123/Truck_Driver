import { useEffect } from 'react';

import type { TripPlan } from '@/features/trip-planner';

import type { MapController } from '../lib/MapController';
import type { RouteSelectListener } from '../types';

/**
 * Keeps the map in step with React: the plan, the selected route, and who hears about
 * clicks. Each effect runs only when its own value changes, so selecting a route does
 * not redraw the plan.
 */
export function usePlanOnMap(
  controller: MapController,
  plan: TripPlan | null,
  selectedRouteId: string | null,
  onSelectRoute: RouteSelectListener,
): void {
  useEffect(() => {
    controller.showPlan(plan);
  }, [controller, plan]);

  useEffect(() => {
    controller.selectRoute(selectedRouteId);
  }, [controller, selectedRouteId]);

  useEffect(() => controller.onRouteSelect(onSelectRoute), [controller, onSelectRoute]);
}
