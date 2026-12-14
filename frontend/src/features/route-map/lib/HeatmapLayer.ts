import type { GeoJSONSource, Map as MapLibreMap } from 'maplibre-gl';

import type { Heatmap, RiskLevel } from '@/features/trip-planner';

import { heatmapFeatures } from './heatmapFeatures';
import { HEATMAP_LAYER_ID, HEATMAP_SOURCE_ID, heatmapColor, heatmapLayer } from './heatmapLayers';
import { LAYER_IDS } from './planLayers';

/**
 * Draws the weather heatmap on a loaded map: one square per corridor cell, colored by its
 * risk at the chosen hour. Created by `MapController` after `RoutePlanLayer`, and placed
 * beneath the route lines and dots, so they stay on top.
 *
 * Every square carries all 49 hours, so a new hour does not send the squares to the map
 * again: `setHour` only swaps the color rule for one that reads another hour. MapLibre
 * then colors the squares again in its worker, from the data it already holds. However
 * fast the slider moves, the rule is swapped at most once a frame, with the latest hour.
 */
export class HeatmapLayer {
  private readonly map: MapLibreMap;
  private levels: readonly RiskLevel[] = [];
  private hour = 0;
  private frameId: number | null = null;

  constructor(map: MapLibreMap) {
    this.map = map;
    map.addSource(HEATMAP_SOURCE_ID, { type: 'geojson', data: heatmapFeatures(null) });
    // Beneath the lowest plan layer. That layer must exist, so this is made after it.
    map.addLayer(heatmapLayer(), LAYER_IDS.otherRoutes);
  }

  /** Draws the heatmap's squares, or clears them for null. */
  setHeatmap(heatmap: Heatmap | null): void {
    this.levels = heatmap?.levels ?? [];
    const source = this.map.getSource<GeoJSONSource>(HEATMAP_SOURCE_ID);
    // setData hands the data to a worker and resolves once it is drawn.
    source?.setData(heatmapFeatures(heatmap)).catch((error: unknown) => {
      console.error('The heatmap could not be drawn.', error);
    });
    this.colorOnNextFrame();
  }

  /** Colors the squares by their risk at departure + `hour` hours. */
  setHour(hour: number): void {
    this.hour = hour;
    this.colorOnNextFrame();
  }

  setVisible(visible: boolean): void {
    this.map.setLayoutProperty(HEATMAP_LAYER_ID, 'visibility', visible ? 'visible' : 'none');
  }

  /** Drops a waiting color change: the map is about to be removed. */
  destroy(): void {
    if (this.frameId !== null) {
      cancelAnimationFrame(this.frameId);
      this.frameId = null;
    }
  }

  private colorOnNextFrame(): void {
    // When a change already waits for the next frame, it will read the latest hour.
    this.frameId ??= requestAnimationFrame(this.applyColor);
  }

  private readonly applyColor = (): void => {
    this.frameId = null;
    this.map.setPaintProperty(HEATMAP_LAYER_ID, 'fill-color', heatmapColor(this.levels, this.hour));
  };
}
