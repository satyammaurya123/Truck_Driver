import { useRef } from 'react';

import type { TripPlan } from '@/features/trip-planner';

import { BASE_MAP_OPTIONS } from '../config';
import { useMapController } from '../hooks/useMapController';
import { usePlanOnMap } from '../hooks/usePlanOnMap';
import '../lib/maplibreSetup';
import type { RouteSelectListener } from '../types';
import { MapStatusMessage } from './MapStatusMessage';
import { RiskLegend } from './RiskLegend';
import styles from './RouteMap.module.css';

interface RouteMapProps {
  plan: TripPlan | null;
  selectedRouteId: string | null;
  onSelectRoute: RouteSelectListener;
}

/**
 * The trip map: every route, with checkpoint dots colored by risk. Clicking a dot opens
 * its ETA and weather; clicking a line or a dot selects that route.
 */
export function RouteMap({ plan, selectedRouteId, onSelectRoute }: RouteMapProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const { controller, status } = useMapController(containerRef, BASE_MAP_OPTIONS);
  usePlanOnMap(controller, plan, selectedRouteId, onSelectRoute);

  return (
    <section className={styles.root} aria-label="Route map">
      <div ref={containerRef} className={styles.canvas} />
      <MapStatusMessage status={status} />
      {plan !== null && status === 'ready' && <RiskLegend />}
    </section>
  );
}
