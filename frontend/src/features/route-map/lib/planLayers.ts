import type {
  AddLayerObject,
  DataDrivenPropertyValueSpecification,
  FilterSpecification,
} from 'maplibre-gl';

import {
  CHECKPOINT_RADIUS_PX,
  DOT_OUTLINE_WIDTH_PX,
  ROUTE_LINE_WIDTH_PX,
  SELECTED_CHECKPOINT_RADIUS_PX,
  SELECTED_ROUTE_LINE_WIDTH_PX,
} from '../config';
import { DOT_OUTLINE_COLOR, RISK_COLORS, ROUTE_COLOR, SELECTED_ROUTE_COLOR } from '../palette';

/**
 * The map sources and layers that draw a plan. Each kind of feature has two layers: one
 * for the selected route and one for the rest. Selecting another route only changes the
 * layers' filters, so the route data is not sent to the map's worker again.
 */

export const ROUTES_SOURCE_ID = 'plan-routes';
export const CHECKPOINTS_SOURCE_ID = 'plan-checkpoints';

export const LAYER_IDS = {
  otherRoutes: 'plan-routes-other',
  otherCheckpoints: 'plan-checkpoints-other',
  selectedRoute: 'plan-route-selected',
  selectedCheckpoints: 'plan-checkpoints-selected',
} as const;

/** The layers a click can hit, top first: dots before lines, the selected route first. */
export const CLICKABLE_LAYER_IDS = [
  LAYER_IDS.selectedCheckpoints,
  LAYER_IDS.selectedRoute,
  LAYER_IDS.otherCheckpoints,
  LAYER_IDS.otherRoutes,
];

const RISK_COLOR: DataDrivenPropertyValueSpecification<string> = [
  'match',
  ['get', 'riskLevel'],
  'low',
  RISK_COLORS.low,
  'moderate',
  RISK_COLORS.moderate,
  'high',
  RISK_COLORS.high,
  'severe',
  RISK_COLORS.severe,
  'no_travel',
  RISK_COLORS.no_travel,
  RISK_COLORS.unknown,
];

/** The selected route's features, or none when nothing is selected. */
function isSelected(routeId: string | null): FilterSpecification {
  return ['==', ['get', 'routeId'], routeId ?? ''];
}

function isNotSelected(routeId: string | null): FilterSpecification {
  return ['!=', ['get', 'routeId'], routeId ?? ''];
}

/** Each layer's filter for this selection. */
export function selectionFilters(routeId: string | null): [string, FilterSpecification][] {
  return [
    [LAYER_IDS.otherRoutes, isNotSelected(routeId)],
    [LAYER_IDS.otherCheckpoints, isNotSelected(routeId)],
    [LAYER_IDS.selectedRoute, isSelected(routeId)],
    [LAYER_IDS.selectedCheckpoints, isSelected(routeId)],
  ];
}

/** Bottom to top: other routes, their dots, the selected route, its dots. */
export function planLayers(routeId: string | null): AddLayerObject[] {
  return [
    {
      id: LAYER_IDS.otherRoutes,
      type: 'line',
      source: ROUTES_SOURCE_ID,
      filter: isNotSelected(routeId),
      layout: { 'line-join': 'round', 'line-cap': 'round' },
      paint: { 'line-color': ROUTE_COLOR, 'line-width': ROUTE_LINE_WIDTH_PX },
    },
    {
      id: LAYER_IDS.otherCheckpoints,
      type: 'circle',
      source: CHECKPOINTS_SOURCE_ID,
      filter: isNotSelected(routeId),
      layout: { 'circle-sort-key': ['get', 'drawOrder'] },
      paint: {
        'circle-color': RISK_COLOR,
        'circle-radius': CHECKPOINT_RADIUS_PX,
        'circle-stroke-color': DOT_OUTLINE_COLOR,
        'circle-stroke-width': DOT_OUTLINE_WIDTH_PX,
      },
    },
    {
      id: LAYER_IDS.selectedRoute,
      type: 'line',
      source: ROUTES_SOURCE_ID,
      filter: isSelected(routeId),
      layout: { 'line-join': 'round', 'line-cap': 'round' },
      paint: { 'line-color': SELECTED_ROUTE_COLOR, 'line-width': SELECTED_ROUTE_LINE_WIDTH_PX },
    },
    {
      id: LAYER_IDS.selectedCheckpoints,
      type: 'circle',
      source: CHECKPOINTS_SOURCE_ID,
      filter: isSelected(routeId),
      layout: { 'circle-sort-key': ['get', 'drawOrder'] },
      paint: {
        'circle-color': RISK_COLOR,
        'circle-radius': SELECTED_CHECKPOINT_RADIUS_PX,
        'circle-stroke-color': DOT_OUTLINE_COLOR,
        'circle-stroke-width': DOT_OUTLINE_WIDTH_PX,
      },
    },
  ];
}
