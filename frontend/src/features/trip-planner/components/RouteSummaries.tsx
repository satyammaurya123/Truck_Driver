import { useId } from 'react';

import { rankRoutes } from '../lib/routeOrder';
import type { TripPlan } from '../types';
import { RouteCard } from './RouteCard';
import styles from './RouteSummaries.module.css';

interface RouteSummariesProps {
  plan: TripPlan;
  selectedRouteId: string | null;
  onSelectRoute: (routeId: string) => void;
}

/**
 * The plan in words: why one route is recommended, the planner's notes, and one card per
 * route in ranked order. Choosing a card selects its route on the map, and the reverse.
 */
export function RouteSummaries({ plan, selectedRouteId, onSelectRoute }: RouteSummariesProps) {
  const headingId = useId();
  // One radio group per plan: only one route can be selected.
  const groupName = useId();
  const routes = rankRoutes(plan);
  const rankedCount = plan.ranked_route_ids.length;

  return (
    <section className={styles.summaries} aria-labelledby={headingId}>
      <h2 id={headingId} className={styles.heading}>
        Routes
      </h2>
      <p className={styles.reason}>{plan.recommendation_reason}</p>
      {plan.notes.length > 0 && (
        <ul className={styles.notes}>
          {plan.notes.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      )}
      <ol className={styles.cards}>
        {routes.map((ranked) => (
          <li key={ranked.route.id}>
            <RouteCard
              ranked={ranked}
              rankedCount={rankedCount}
              timeZone={plan.time_zone}
              groupName={groupName}
              isSelected={ranked.route.id === selectedRouteId}
              onSelect={onSelectRoute}
            />
          </li>
        ))}
      </ol>
    </section>
  );
}
