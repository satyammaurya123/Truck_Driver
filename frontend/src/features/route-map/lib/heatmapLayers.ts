import type { AddLayerObject, DataDrivenPropertyValueSpecification } from 'maplibre-gl';

import type { RiskLevel } from '@/features/trip-planner';

import { HEATMAP_OPACITY, RISK_COLORS } from '../palette';
import { hourProperty } from './heatmapFeatures';

/** The map source and layer that draw the heatmap's squares. */

export const HEATMAP_SOURCE_ID = 'heatmap-cells';
export const HEATMAP_LAYER_ID = 'heatmap-cells';

/**
 * The color rule for one hour: read the square's level number for that hour, look it up
 * in `levels`, and use that level's risk color. A missing hour, or a number with no level,
 * gets the Unknown color: MapLibre's `match` uses its last value when nothing matches.
 */
export function heatmapColor(
  levels: readonly RiskLevel[],
  hour: number,
): DataDrivenPropertyValueSpecification<string> {
  // `match` needs at least one number and color pair, so the first is written out.
  const [first, ...rest] = levels;
  if (first === undefined) {
    return RISK_COLORS.unknown;
  }
  return [
    'match',
    ['get', hourProperty(hour)],
    0,
    RISK_COLORS[first],
    ...rest.flatMap((level, index) => [index + 1, RISK_COLORS[level]]),
    RISK_COLORS.unknown,
  ];
}

/** One fill layer. Its color rule is set for an hour once a heatmap arrives. */
export function heatmapLayer(): AddLayerObject {
  return {
    id: HEATMAP_LAYER_ID,
    type: 'fill',
    source: HEATMAP_SOURCE_ID,
    paint: { 'fill-color': heatmapColor([], 0), 'fill-opacity': HEATMAP_OPACITY },
  };
}
