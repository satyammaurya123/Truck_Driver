import type { PlannedRoute, TripPlan } from '../types';

/** A route with its place in the back end's ranking. */
export interface RankedRoute {
  route: PlannedRoute;
  /** 1 is the best. Null when the route was left out of the ranking for a No Travel checkpoint. */
  rank: number | null;
  isRecommended: boolean;
}

/**
 * The routes in the order to show them: ranked routes from best to worst, then the routes
 * the ranking left out, in the order the back end sent them. The back end ranks; this
 * only puts its answer in order.
 */
export function rankRoutes(plan: TripPlan): RankedRoute[] {
  const routesById = new Map(plan.routes.map((route) => [route.id, route]));
  const ranked = plan.ranked_route_ids.flatMap((routeId, index) => {
    const route = routesById.get(routeId);
    return route === undefined
      ? []
      : [{ route, rank: index + 1, isRecommended: routeId === plan.recommended_route_id }];
  });

  const rankedIds = new Set(plan.ranked_route_ids);
  const unranked = plan.routes
    .filter((route) => !rankedIds.has(route.id))
    .map((route) => ({ route, rank: null, isRecommended: false }));

  return [...ranked, ...unranked];
}

/**
 * The route to show first: the recommended one, or, when every route has a No Travel
 * checkpoint, the first in the list.
 */
export function defaultRouteId(plan: TripPlan): string | null {
  return plan.recommended_route_id ?? rankRoutes(plan)[0]?.route.id ?? null;
}
