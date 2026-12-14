import {
  describeRisk,
  formatCheckpointEta,
  formatPrecipitation,
  formatWindMph,
} from '../lib/format';
import type { PlannedRoute } from '../types';
import styles from './RouteSummaries.module.css';

interface CheckpointTableProps {
  route: PlannedRoute;
  timeZone: string;
}

/**
 * Every checkpoint of one route as a table: the same facts as the map's popups, for
 * keyboard and screen reader users, who cannot click a dot on the map.
 */
export function CheckpointTable({ route, timeZone }: CheckpointTableProps) {
  return (
    <details className={styles.checkpoints}>
      <summary>Checkpoints ({route.checkpoints.length})</summary>
      <div className={styles.tableScroll}>
        <table>
          <thead>
            <tr>
              <th scope="col">Mile</th>
              <th scope="col">ETA</th>
              <th scope="col">Risk</th>
              <th scope="col">Wind (mph)</th>
              <th scope="col">Gusts (mph)</th>
              <th scope="col">Rain (in/hr)</th>
              <th scope="col">Snow (in/hr)</th>
            </tr>
          </thead>
          <tbody>
            {route.checkpoints.map((checkpoint) => (
              <tr key={checkpoint.mile}>
                <th scope="row">{checkpoint.mile.toFixed(1)}</th>
                <td>{formatCheckpointEta(checkpoint, timeZone)}</td>
                <td>{describeRisk(checkpoint)}</td>
                <td>{formatWindMph(checkpoint.weather?.wind_mph ?? null)}</td>
                <td>{formatWindMph(checkpoint.weather?.wind_gust_mph ?? null)}</td>
                <td>{formatPrecipitation(checkpoint.weather?.rain_in_per_hr ?? null)}</td>
                <td>{formatPrecipitation(checkpoint.weather?.snow_in_per_hr ?? null)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}
