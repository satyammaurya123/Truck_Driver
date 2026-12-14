import { tripPlanSchema } from '../schemas';
import type { PlannedCheckpoint, PlannedRoute, TripPlan } from '../../types';
import recordedPlan from './tripPlan.json';

/**
 * Plans for tests. The recorded plan comes from the back end's real serializer (how to make
 * it again: docs/ARCHITECTURE.md, "Tests"); the three-route plan is built from it, so its
 * shape stays real.
 */

export function oneRoutePlan(): TripPlan {
  return tripPlanSchema.parse(recordedPlan);
}

function firstRoute(plan: TripPlan): PlannedRoute {
  const route = plan.routes[0];
  if (route === undefined) {
    throw new Error('The recorded plan has no route.');
  }
  return route;
}

function withLevel(
  checkpoint: PlannedCheckpoint,
  level: PlannedCheckpoint['risk_level'],
): PlannedCheckpoint {
  return { ...checkpoint, risk_level: level, deciding_factor: level === 'low' ? null : 'wind' };
}

/**
 * Route A (recommended), Route B (ranked second, slower, with a truck warning) and
 * Route C (left out: one No Travel checkpoint). The back end sends them A, C, B.
 */
export function threeRoutePlan(): TripPlan {
  const plan = oneRoutePlan();
  const routeA = firstRoute(plan);
  const routeB: PlannedRoute = {
    ...routeA,
    id: 'route-b',
    label: 'Route B',
    duration_seconds: 4500,
    warnings: ['Truck restriction: low bridge'],
    checkpoints: routeA.checkpoints.map((checkpoint, index) =>
      withLevel(checkpoint, index === 1 ? 'high' : 'low'),
    ),
  };
  const routeC: PlannedRoute = {
    ...routeA,
    id: 'route-c',
    label: 'Route C',
    has_no_travel: true,
    checkpoints: routeA.checkpoints.map((checkpoint, index) =>
      withLevel(checkpoint, index === 2 ? 'no_travel' : 'low'),
    ),
  };
  return {
    ...plan,
    routes: [routeA, routeC, routeB],
    recommended_route_id: 'route-a',
    recommendation_reason: 'Severe miles are tied; Route A has the fewest High miles.',
    ranked_route_ids: ['route-a', 'route-b'],
    notes: [],
  };
}
