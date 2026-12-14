import { describe, expect, it } from 'vitest';

import { RISK_LEVELS, type RiskLevel } from '@/features/trip-planner';

import { HEATMAP_OPACITY, RISK_COLORS } from '../palette';
import { HEATMAP_LAYER_ID, HEATMAP_SOURCE_ID, heatmapColor, heatmapLayer } from './heatmapLayers';

describe('heatmapColor', () => {
  it('reads the hour asked and gives each level number its risk color', () => {
    expect(heatmapColor(RISK_LEVELS, 5)).toEqual([
      'match',
      ['get', 'h5'],
      0,
      RISK_COLORS.low,
      1,
      RISK_COLORS.moderate,
      2,
      RISK_COLORS.high,
      3,
      RISK_COLORS.severe,
      4,
      RISK_COLORS.no_travel,
      5,
      RISK_COLORS.unknown,
      RISK_COLORS.unknown,
    ]);
  });

  it('follows the order of levels the answer sends, not its own', () => {
    const levels: RiskLevel[] = ['severe', 'low'];

    expect(heatmapColor(levels, 0)).toEqual([
      'match',
      ['get', 'h0'],
      0,
      RISK_COLORS.severe,
      1,
      RISK_COLORS.low,
      RISK_COLORS.unknown,
    ]);
  });

  it('is the Unknown color when there are no levels yet', () => {
    expect(heatmapColor([], 0)).toBe(RISK_COLORS.unknown);
  });
});

describe('heatmapLayer', () => {
  it('is one see-through fill layer on the heatmap source', () => {
    expect(heatmapLayer()).toEqual({
      id: HEATMAP_LAYER_ID,
      type: 'fill',
      source: HEATMAP_SOURCE_ID,
      paint: { 'fill-color': RISK_COLORS.unknown, 'fill-opacity': HEATMAP_OPACITY },
    });
  });
});
