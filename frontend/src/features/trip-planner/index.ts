// The trip-planner feature's public API. Other code imports from here, never from its folders.
export { PlanStatus } from './components/PlanStatus';
export { RouteSummaries } from './components/RouteSummaries';
export { TripForm } from './components/TripForm';
export { useRouteSelection, type RouteSelection } from './hooks/useRouteSelection';
export { useTripPlan, type TripPlanState } from './hooks/useTripPlan';
export { describeCheckpoint, formatTimeIn, RISK_LABELS, type DetailRow } from './lib/format';
export { RISK_LEVELS } from './lib/schemas';
export type {
  Heatmap,
  HeatmapCell,
  PlannedCheckpoint,
  PlannedRoute,
  RiskLevel,
  TripPlan,
} from './types';
