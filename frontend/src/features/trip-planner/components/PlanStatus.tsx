import type { TripPlan } from '../types';

interface PlanStatusProps {
  isPlanning: boolean;
  plan: TripPlan | null;
}

/**
 * One short line about the plan: working on it, or what came back. A live region, so
 * screen readers announce it; the reason and the details are in the route summaries.
 */
export function PlanStatus({ isPlanning, plan }: PlanStatusProps) {
  return <p role="status">{statusText(isPlanning, plan)}</p>;
}

function statusText(isPlanning: boolean, plan: TripPlan | null): string {
  if (isPlanning) {
    return 'Planning routes and checking the weather…';
  }
  if (plan === null) {
    return '';
  }
  const count = plan.routes.length;
  const routes = `${String(count)} ${count === 1 ? 'route' : 'routes'} planned.`;
  const recommended = plan.routes.find((route) => route.id === plan.recommended_route_id);
  return recommended === undefined
    ? `${routes} No route is recommended.`
    : `${routes} ${recommended.label} is recommended.`;
}
