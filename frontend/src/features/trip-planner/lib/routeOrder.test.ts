import { describe, expect, it } from 'vitest';

import { oneRoutePlan, threeRoutePlan } from './fixtures/plans';
import { defaultRouteId, rankRoutes } from './routeOrder';

describe('rankRoutes', () => {
  it('puts ranked routes first, best first, and the left-out route last', () => {
    const order = rankRoutes(threeRoutePlan()).map(({ route, rank, isRecommended }) => ({
      id: route.id,
      rank,
      isRecommended,
    }));

    expect(order).toEqual([
      { id: 'route-a', rank: 1, isRecommended: true },
      { id: 'route-b', rank: 2, isRecommended: false },
      { id: 'route-c', rank: null, isRecommended: false },
    ]);
  });

  it('skips a ranked id that names no route', () => {
    const plan = { ...oneRoutePlan(), ranked_route_ids: ['route-x', 'route-a'] };

    expect(rankRoutes(plan).map(({ route, rank }) => [route.id, rank])).toEqual([['route-a', 2]]);
  });
});

describe('defaultRouteId', () => {
  it('starts on the recommended route', () => {
    expect(defaultRouteId(threeRoutePlan())).toBe('route-a');
  });

  it('starts on the first route when every route has No Travel', () => {
    const plan = { ...threeRoutePlan(), recommended_route_id: null, ranked_route_ids: [] };

    expect(defaultRouteId(plan)).toBe('route-a');
  });

  it('has nothing to start on without routes', () => {
    const plan = {
      ...oneRoutePlan(),
      routes: [],
      recommended_route_id: null,
      ranked_route_ids: [],
    };

    expect(defaultRouteId(plan)).toBeNull();
  });
});
