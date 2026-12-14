import { useId } from 'react';

import {
  formatAverageRisk,
  formatDuration,
  formatMiles,
  formatTimeIn,
  RISK_LABELS,
} from '../lib/format';
import type { RankedRoute } from '../lib/routeOrder';
import { RISK_LEVELS } from '../lib/schemas';
import { CheckpointTable } from './CheckpointTable';
import styles from './RouteSummaries.module.css';

interface RouteCardProps {
  ranked: RankedRoute;
  /** How many routes the back end ranked, for "Ranked 2 of 3". */
  rankedCount: number;
  timeZone: string;
  groupName: string;
  isSelected: boolean;
  onSelect: (routeId: string) => void;
}

/** One route's summary: its standing, time, distance and risk, and a way to select it. */
export function RouteCard({
  ranked,
  rankedCount,
  timeZone,
  groupName,
  isSelected,
  onSelect,
}: RouteCardProps) {
  const { route } = ranked;
  const headingId = useId();

  return (
    <article className={isSelected ? styles.selectedCard : styles.card} aria-labelledby={headingId}>
      <h3 id={headingId} className={styles.cardHeading}>
        {route.label}
      </h3>
      <p className={styles.standing}>{standing(ranked, rankedCount)}</p>

      {/* A radio, not a button: one route is selected at a time, and arrow keys move it. */}
      <label className={styles.choice}>
        <input
          type="radio"
          name={groupName}
          checked={isSelected}
          onChange={() => {
            onSelect(route.id);
          }}
        />
        Show on the map
      </label>

      <dl className={styles.facts}>
        <dt>Distance</dt>
        <dd>{formatMiles(route.distance_miles)}</dd>
        <dt>Driving time</dt>
        <dd>{formatDuration(route.duration_seconds)}</dd>
        <dt>Arrival</dt>
        <dd>{formatTimeIn(route.arrival_utc, timeZone)}</dd>
        <dt>Average risk</dt>
        <dd>{formatAverageRisk(route.average_risk)}</dd>
      </dl>

      <table className={styles.riskMiles}>
        <caption>Miles at each risk level</caption>
        <thead>
          <tr>
            <th scope="col">Risk</th>
            <th scope="col">Miles</th>
          </tr>
        </thead>
        <tbody>
          {RISK_LEVELS.map((level) => (
            <tr key={level}>
              <th scope="row">{RISK_LABELS[level]}</th>
              <td>{route.miles_by_level[level].toFixed(1)}</td>
            </tr>
          ))}
        </tbody>
      </table>

      {route.warnings.length > 0 && (
        <ul className={styles.warnings} aria-label="Warnings">
          {route.warnings.map((warning) => (
            <li key={warning}>{warning}</li>
          ))}
        </ul>
      )}

      {/* Only the selected route lists its checkpoints, to keep the page short. */}
      {isSelected && <CheckpointTable route={route} timeZone={timeZone} />}
    </article>
  );
}

function standing({ rank, isRecommended }: RankedRoute, rankedCount: number): string {
  if (isRecommended) {
    return 'Recommended';
  }
  if (rank === null) {
    return 'Not ranked: it has a No Travel checkpoint';
  }
  return `Ranked ${String(rank)} of ${String(rankedCount)}`;
}
