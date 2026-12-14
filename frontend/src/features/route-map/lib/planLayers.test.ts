import { describe, expect, it } from 'vitest';

import { RISK_LEVELS } from '@/features/trip-planner';

import { RISK_COLORS } from '../palette';
import { LAYER_IDS, planLayers, selectionFilters } from './planLayers';

describe('planLayers', () => {
  it('stacks the selected route and its dots above the others', () => {
    expect(planLayers(null).map((layer) => layer.id)).toEqual([
      LAYER_IDS.otherRoutes,
      LAYER_IDS.otherCheckpoints,
      LAYER_IDS.selectedRoute,
      LAYER_IDS.selectedCheckpoints,
    ]);
  });

  it('colors a dot for every risk level', () => {
    const dots = planLayers(null).find((layer) => layer.id === LAYER_IDS.selectedCheckpoints);
    const paint = dots !== undefined && 'paint' in dots ? JSON.stringify(dots.paint) : '';

    for (const level of RISK_LEVELS) {
      expect(paint).toContain(RISK_COLORS[level]);
    }
  });
});

describe('selectionFilters', () => {
  it('splits the features by the selected route', () => {
    expect(Object.fromEntries(selectionFilters('route-b'))).toEqual({
      [LAYER_IDS.otherRoutes]: ['!=', ['get', 'routeId'], 'route-b'],
      [LAYER_IDS.otherCheckpoints]: ['!=', ['get', 'routeId'], 'route-b'],
      [LAYER_IDS.selectedRoute]: ['==', ['get', 'routeId'], 'route-b'],
      [LAYER_IDS.selectedCheckpoints]: ['==', ['get', 'routeId'], 'route-b'],
    });
  });

  it('selects nothing for null, so every route is drawn alike', () => {
    expect(selectionFilters(null)).toContainEqual([
      LAYER_IDS.selectedRoute,
      ['==', ['get', 'routeId'], ''],
    ]);
  });
});
