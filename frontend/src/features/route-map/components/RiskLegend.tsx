import { useId } from 'react';

import { RISK_LABELS, RISK_LEVELS } from '@/features/trip-planner';

import { RISK_COLORS } from '../palette';
import styles from './RiskLegend.module.css';

/**
 * What each color means, for the dots and the heatmap's squares alike. The swatch is
 * decoration; the level is in words beside it.
 */
export function RiskLegend() {
  const titleId = useId();

  return (
    <div className={styles.legend}>
      <p id={titleId} className={styles.title}>
        Risk level
      </p>
      <ul className={styles.items} aria-labelledby={titleId}>
        {RISK_LEVELS.map((level) => (
          <li key={level} className={styles.item}>
            <span
              className={styles.swatch}
              style={{ backgroundColor: RISK_COLORS[level] }}
              aria-hidden="true"
            />
            {RISK_LABELS[level]}
          </li>
        ))}
      </ul>
    </div>
  );
}
