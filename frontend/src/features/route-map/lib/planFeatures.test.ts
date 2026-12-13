import { describe, expect, it } from 'vitest';

import { twoRoutePlan } from './fixtures/testPlan';
import { checkpointFeatures, planBounds, routeFeatures } from './planFeatures';

describe('routeFeatures', () => {
  it('makes one line per route, tagged with its id', () => {
    const lines = routeFeatures(twoRoutePlan()).features;

    expect(lines.map((line) => line.properties.routeId)).toEqual(['route-a', 'route-b']);
    expect(lines[0]?.geometry.coordinates).toEqual([
      [-100, 40],
      [-99, 40],
    ]);
  });

  it('is empty without a plan', () => {
    expect(routeFeatures(null)).toEqual({ type: 'FeatureCollection', features: [] });
  });
});

describe('checkpointFeatures', () => {
  it('makes one dot per checkpoint at [lng, lat], with its route, place and level', () => {
    const dots = checkpointFeatures(twoRoutePlan()).features;

    expect(dots).toHaveLength(6);
    expect(dots[4]).toEqual({
      type: 'Feature',
      geometry: { type: 'Point', coordinates: [-99.5, 41] },
      properties: { routeId: 'route-b', checkpointIndex: 1, riskLevel: 'severe', drawOrder: 4 },
    });
  });

  it('draws worse levels above safer ones, and Unknown just above Low', () => {
    const plan = twoRoutePlan();
    const levels = ['low', 'unknown', 'moderate', 'high', 'severe', 'no_travel'] as const;
    const route = plan.routes[0];
    if (route === undefined) {
      throw new Error('The test plan has no route.');
    }
    const firstCheckpoint = route.checkpoints[0];
    if (firstCheckpoint === undefined) {
      throw new Error('The test route has no checkpoint.');
    }
    route.checkpoints = levels.map((level) => ({ ...firstCheckpoint, risk_level: level }));

    const orders = checkpointFeatures({ ...plan, routes: [route] }).features.map(
      (dot) => dot.properties.drawOrder,
    );

    expect(orders).toEqual([0, 1, 2, 3, 4, 5]);
  });
});

describe('planBounds', () => {
  it('boxes every route', () => {
    expect(planBounds(twoRoutePlan())).toEqual([
      [-100, 40],
      [-98.5, 41],
    ]);
  });

  it('has no box without lines', () => {
    expect(planBounds({ ...twoRoutePlan(), routes: [] })).toBeNull();
  });
});
