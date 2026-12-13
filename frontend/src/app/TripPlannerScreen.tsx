import { RouteMap } from '@/features/route-map';
import {
  PlanStatus,
  RouteSummaries,
  TripForm,
  useRouteSelection,
  useTripPlan,
} from '@/features/trip-planner';

import { AppLayout } from './AppLayout';

/**
 * The one screen: the form, status and route summaries in the side panel, the map in the
 * main area. The plan and the selected route live here, above both, so the summaries and
 * the map always show the same selection.
 */
export function TripPlannerScreen() {
  const trip = useTripPlan();
  const selection = useRouteSelection(trip.plan);

  return (
    <AppLayout
      sidebar={
        <>
          <TripForm
            isPlanning={trip.isPlanning}
            planError={trip.error}
            onSubmit={trip.submit}
            onEdit={trip.dismissError}
          />
          <PlanStatus isPlanning={trip.isPlanning} plan={trip.plan} />
          {trip.plan !== null && (
            <RouteSummaries
              plan={trip.plan}
              selectedRouteId={selection.selectedRouteId}
              onSelectRoute={selection.selectRoute}
            />
          )}
        </>
      }
    >
      <RouteMap
        plan={trip.plan}
        selectedRouteId={selection.selectedRouteId}
        onSelectRoute={selection.selectRoute}
      />
    </AppLayout>
  );
}
