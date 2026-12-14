import { useEffect } from 'react';

import type { Heatmap } from '@/features/trip-planner';

import type { MapController } from '../lib/MapController';
import type { HourSource } from '../types';

/**
 * Keeps the map's heatmap in step with the screen: the squares, the hour, and whether
 * they show. The hour skips React: the map listens to it, so dragging the slider renders
 * nothing here. A new `hour` (a new plan) is read at once, then listened to.
 */
export function useHeatmapOnMap(
  controller: MapController,
  heatmap: Heatmap | null,
  hour: HourSource,
  visible: boolean,
): void {
  useEffect(() => {
    controller.showHeatmap(heatmap);
  }, [controller, heatmap]);

  useEffect(() => {
    const showHour = (): void => {
      controller.setHeatmapHour(hour.get());
    };
    showHour();
    return hour.subscribe(showHour);
  }, [controller, hour]);

  useEffect(() => {
    controller.setHeatmapVisible(visible);
  }, [controller, visible]);
}
