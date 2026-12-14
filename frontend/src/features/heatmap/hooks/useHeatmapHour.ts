import { useState, useSyncExternalStore } from 'react';

import type { Heatmap } from '@/features/trip-planner';

import { HeatmapHour } from '../lib/HeatmapHour';

interface HourForHeatmap {
  heatmap: Heatmap | null;
  hour: HeatmapHour;
}

/**
 * The slider's hour for this heatmap, for the screen to hand to the slider and the map.
 * A new heatmap (a new plan) gets a new `HeatmapHour`, so it starts at hour 0, the
 * departure, as a new plan starts on its recommended route.
 */
export function useHeatmapHour(heatmap: Heatmap | null): HeatmapHour {
  const [current, setCurrent] = useState<HourForHeatmap>(() => ({
    heatmap,
    hour: new HeatmapHour(),
  }));
  if (current.heatmap === heatmap) {
    return current.hour;
  }
  // Replaced while rendering, as React advises for state that follows a prop: no effect,
  // and no frame in which the new plan shows the old hour.
  const next = { heatmap, hour: new HeatmapHour() };
  setCurrent(next);
  return next.hour;
}

/** The current hour. Each change renders again only the component that calls this. */
export function useHourValue(hour: HeatmapHour): number {
  // The third argument is the value while rendering to HTML (the tests do that).
  return useSyncExternalStore(hour.subscribe, hour.get, hour.get);
}
