import type { FeatureCollection, Polygon, Position } from 'geojson';

import type { Heatmap, HeatmapCell } from '@/features/trip-planner';

/**
 * Turns the plan's heatmap into GeoJSON squares, the format MapLibre draws.
 *
 * Each square carries its level for every hour as a separate property, `h0` to `h48`, so
 * the map's color rule reads one hour with a plain `get`. The level is a position in the
 * heatmap's `levels`, as the answer sends it.
 */

/** `h0` to `h48`: the cell's level at departure + N hours. */
export type HeatmapCellProperties = Record<string, number>;

export type HeatmapCollection = FeatureCollection<Polygon, HeatmapCellProperties>;

/** The property that holds a cell's level at departure + `hour` hours. */
export function hourProperty(hour: number): string {
  return `h${String(hour)}`;
}

export function heatmapFeatures(heatmap: Heatmap | null): HeatmapCollection {
  const halfSizeDeg = (heatmap?.cell_size_deg ?? 0) / 2;
  return {
    type: 'FeatureCollection',
    features: (heatmap?.cells ?? []).map((cell) => ({
      type: 'Feature',
      geometry: { type: 'Polygon', coordinates: [square(cell, halfSizeDeg)] },
      properties: Object.fromEntries(
        cell.hours.map((level, hour) => [hourProperty(hour), level] as const),
      ),
    })),
  };
}

/** The cell's square as a closed ring of [lng, lat], counterclockwise as GeoJSON asks. */
function square(cell: HeatmapCell, halfSizeDeg: number): Position[] {
  const west = cell.lng - halfSizeDeg;
  const east = cell.lng + halfSizeDeg;
  const south = cell.lat - halfSizeDeg;
  const north = cell.lat + halfSizeDeg;
  return [
    [west, south],
    [east, south],
    [east, north],
    [west, north],
    [west, south],
  ];
}
