import type { MapStatus } from '../types';
import styles from './MapStatusMessage.module.css';

interface MapStatusMessageProps {
  status: MapStatus;
}

/** Tells the user why the map is not showing yet. Renders nothing once the map is ready. */
export function MapStatusMessage({ status }: MapStatusMessageProps) {
  switch (status) {
    case 'ready':
      return null;
    case 'loading':
      return (
        <p role="status" className={styles.message}>
          Loading map…
        </p>
      );
    case 'failed':
      return (
        <p role="alert" className={styles.message}>
          The map could not load. Check your connection and reload the page.
        </p>
      );
  }
}
