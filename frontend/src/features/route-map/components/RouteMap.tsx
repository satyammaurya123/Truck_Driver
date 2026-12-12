import { useRef } from 'react';

import { BASE_MAP_OPTIONS } from '../config';
import { useMapController } from '../hooks/useMapController';
import '../lib/maplibreSetup';
import { MapStatusMessage } from './MapStatusMessage';
import styles from './RouteMap.module.css';

/** The trip map. It shows the base map now; routes, checkpoints and the heatmap come next. */
export function RouteMap() {
  const containerRef = useRef<HTMLDivElement>(null);
  const status = useMapController(containerRef, BASE_MAP_OPTIONS);

  return (
    <section className={styles.root} aria-label="Route map">
      <div ref={containerRef} className={styles.canvas} />
      <MapStatusMessage status={status} />
    </section>
  );
}
