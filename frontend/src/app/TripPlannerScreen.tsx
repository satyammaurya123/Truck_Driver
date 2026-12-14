import { useState } from 'react';

import { HeatmapControls, useHeatmapHour } from '@/features/heatmap';
import { RouteMap } from '@/features/route-map';
import { ServerStatusMessage, useServerState } from '@/features/server-status';
import {
  PlanStatus,
  RouteSummaries,
  TripForm,
  useRouteSelection,
  useTripPlan,
} from '@/features/trip-planner';

import { AppLayout } from './AppLayout';

/**
 * The one screen: the server's status, the form, the plan's status, heatmap controls and
 * route summaries in the side panel, the map in the main area. The plan, the selected
 * route and the heatmap's hour live here, above both, so the panel and the map always
 * agree.
 *
 * The server check starts when the screen opens, so a sleeping free host wakes while the
 * driver types.
 *
 * The hour is not React state: dragging the slider would render the whole screen again.
 * `HeatmapHour` tells only the slider and the map.
 */
export function TripPlannerScreen() {
  const serverState = useServerState();
  const trip = useTripPlan();
  const selection = useRouteSelection(trip.plan);
  const heatmap = trip.plan?.heatmap ?? null;
  const heatmapHour = useHeatmapHour(heatmap);
  // One click at a time, so plain React state. It is kept from one plan to the next.
  const [showHeatmap, setShowHeatmap] = useState(true);

  return (
    <AppLayout
      sidebar={
        <>
          <ServerStatusMessage state={serverState} />
          <TripForm
            isPlanning={trip.isPlanning}
            planError={trip.error}
            onSubmit={trip.submit}
            onEdit={trip.dismissError}
          />
          <PlanStatus isPlanning={trip.isPlanning} plan={trip.plan} />
          {trip.plan !== null && heatmap !== null && (
            <HeatmapControls
              heatmap={heatmap}
              timeZone={trip.plan.time_zone}
              hour={heatmapHour}
              visible={showHeatmap}
              onVisibleChange={setShowHeatmap}
            />
          )}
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
        heatmapHour={heatmapHour}
        heatmapVisible={showHeatmap}
      />
    </AppLayout>
  );
}
