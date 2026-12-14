import { describe, expect, it } from 'vitest';

import { twoCellHeatmap } from './fixtures/testPlan';
import { heatmapFeatures, hourProperty } from './heatmapFeatures';

describe('hourProperty', () => {
  it('names the property of each hour, h0 to h48', () => {
    expect(hourProperty(0)).toBe('h0');
    expect(hourProperty(48)).toBe('h48');
  });
});

describe('heatmapFeatures', () => {
  it('makes one square per cell, centered on the cell and cell_size_deg wide', () => {
    const features = heatmapFeatures(twoCellHeatmap()).features;

    expect(features).toHaveLength(2);
    expect(features[0]?.geometry).toEqual({
      type: 'Polygon',
      // Counterclockwise from the south-west corner, closed.
      coordinates: [
        [
          [-100, 40],
          [-99.5, 40],
          [-99.5, 40.5],
          [-100, 40.5],
          [-100, 40],
        ],
      ],
    });
  });

  it('gives each square one property per hour, holding its level number', () => {
    const heatmap = twoCellHeatmap();

    const properties = heatmapFeatures(heatmap).features[0]?.properties;

    expect(Object.keys(properties ?? {})).toHaveLength(heatmap.hour_count);
    expect(properties?.h0).toBe(heatmap.cells[0]?.hours[0]);
    expect(properties?.h24).toBe(heatmap.cells[0]?.hours[24]);
    expect(properties?.h48).toBe(heatmap.cells[0]?.hours[48]);
  });

  it('gives no squares for no heatmap', () => {
    expect(heatmapFeatures(null).features).toEqual([]);
  });
});
