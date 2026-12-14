import { useRef } from 'react';

import type { TripPlan } from '@/features/trip-planner';

import { BASE_MAP_OPTIONS } from '../config';
import { useHeatmapOnMap } from '../hooks/useHeatmapOnMap';
import { useMapController } from '../hooks/useMapController';
import { usePlanOnMap } from '../hooks/usePlanOnMap';
import '../lib/maplibreSetup';
import type { HourSource, RouteSelectListener } from '../types';
import { MapStatusMessage } from './MapStatusMessage';
import { RiskLegend } from './RiskLegend';
import styles from './RouteMap.module.css';

interface RouteMapProps {
  plan: TripPlan | null;
  selectedRouteId: string | null;
  onSelectRoute: RouteSelectListener;
  /** The heatmap's hour. The map listens to it, so a new hour renders nothing here. */
  heatmapHour: HourSource;
  heatmapVisible: boolean;
}

/**
 * The trip map: every route, with checkpoint dots colored by risk, over the weather
 * heatmap's squares. Clicking a dot opens its ETA and weather; clicking a line or a dot
 * selects that route.
 */
export function RouteMap({
  plan,
  selectedRouteId,
  onSelectRoute,
  heatmapHour,
  heatmapVisible,
}: RouteMapProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const { controller, status } = useMapController(containerRef, BASE_MAP_OPTIONS);
  usePlanOnMap(controller, plan, selectedRouteId, onSelectRoute);
  useHeatmapOnMap(controller, plan?.heatmap ?? null, heatmapHour, heatmapVisible);

  return (
    <section className={styles.root} aria-label="Route map">
      <div ref={containerRef} className={styles.canvas} />
      <MapStatusMessage status={status} />
      {plan !== null && status === 'ready' && <RiskLegend />}
    </section>
  );
}
