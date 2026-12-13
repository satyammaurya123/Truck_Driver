import type { GeoJSON } from 'geojson';
import {
  Popup,
  type GeoJSONSource,
  type Map as MapLibreMap,
  type MapGeoJSONFeature,
  type MapMouseEvent,
} from 'maplibre-gl';

import { describeCheckpoint, type TripPlan } from '@/features/trip-planner';

import { CLICK_TOLERANCE_PX, PLAN_FIT_PADDING_PX, POPUP_MAX_WIDTH } from '../config';
import type { RouteSelectListener } from '../types';
import { checkpointFeatures, planBounds, routeFeatures } from './planFeatures';
import {
  CHECKPOINTS_SOURCE_ID,
  CLICKABLE_LAYER_IDS,
  planLayers,
  ROUTES_SOURCE_ID,
  selectionFilters,
} from './planLayers';
import { popupContent } from './popupContent';

/** What a click landed on. */
type Hit =
  | { kind: 'checkpoint'; routeId: string; checkpointIndex: number }
  | { kind: 'route'; routeId: string };

/**
 * Draws one trip plan on a loaded map: route lines, checkpoint dots colored by risk, and
 * a popup for the clicked dot. Created by `MapController` once the base map has loaded.
 *
 * A click on a line or a dot reports its route to `onRouteClick`; React then decides the
 * selection and calls `select`. So the map and the summaries always agree.
 */
export class RoutePlanLayer {
  private readonly map: MapLibreMap;
  private readonly onRouteClick: RouteSelectListener;
  private plan: TripPlan | null = null;
  private popup: Popup | null = null;

  constructor(map: MapLibreMap, onRouteClick: RouteSelectListener) {
    this.map = map;
    this.onRouteClick = onRouteClick;

    map.addSource(ROUTES_SOURCE_ID, { type: 'geojson', data: routeFeatures(null) });
    map.addSource(CHECKPOINTS_SOURCE_ID, { type: 'geojson', data: checkpointFeatures(null) });
    for (const layer of planLayers(null)) {
      map.addLayer(layer);
    }

    map.on('click', this.handleClick);
    map.on('mouseenter', CLICKABLE_LAYER_IDS, this.showPointer);
    map.on('mouseleave', CLICKABLE_LAYER_IDS, this.hidePointer);
  }

  /** Draws the plan, or clears the map for null, and zooms to the trip. */
  setPlan(plan: TripPlan | null): void {
    this.plan = plan;
    this.closePopup();
    this.setSourceData(ROUTES_SOURCE_ID, routeFeatures(plan));
    this.setSourceData(CHECKPOINTS_SOURCE_ID, checkpointFeatures(plan));

    const bounds = plan === null ? null : planBounds(plan);
    if (bounds !== null) {
      this.map.fitBounds(bounds, { padding: PLAN_FIT_PADDING_PX });
    }
  }

  /** Puts the route on top and draws it larger. Null selects nothing. */
  select(routeId: string | null): void {
    for (const [layerId, filter] of selectionFilters(routeId)) {
      this.map.setFilter(layerId, filter);
    }
  }

  /** Removes what the map's own `remove` leaves behind: the popup. */
  destroy(): void {
    this.closePopup();
  }

  private setSourceData(sourceId: string, data: GeoJSON): void {
    const source = this.map.getSource<GeoJSONSource>(sourceId);
    // setData hands the data to a worker and resolves once it is drawn.
    source?.setData(data).catch((error: unknown) => {
      console.error('The plan could not be drawn.', error);
    });
  }

  private readonly handleClick = (event: MapMouseEvent): void => {
    const hit = this.hitAt(event);
    if (hit === null) {
      this.closePopup();
      return;
    }
    if (hit.kind === 'checkpoint') {
      this.openPopup(hit.routeId, hit.checkpointIndex);
    } else {
      this.closePopup();
    }
    this.onRouteClick(hit.routeId);
  };

  /** The top dot near the click, or else the top line near it. */
  private hitAt(event: MapMouseEvent): Hit | null {
    const { x, y } = event.point;
    const features = this.map.queryRenderedFeatures(
      [
        [x - CLICK_TOLERANCE_PX, y - CLICK_TOLERANCE_PX],
        [x + CLICK_TOLERANCE_PX, y + CLICK_TOLERANCE_PX],
      ],
      { layers: CLICKABLE_LAYER_IDS },
    );
    const hits = features.map(toHit).filter((hit) => hit !== null);
    return hits.find((hit) => hit.kind === 'checkpoint') ?? hits[0] ?? null;
  }

  private openPopup(routeId: string, checkpointIndex: number): void {
    const plan = this.plan;
    const route = plan?.routes.find((candidate) => candidate.id === routeId);
    const checkpoint = route?.checkpoints[checkpointIndex];
    if (plan === null || route === undefined || checkpoint === undefined) {
      return;
    }
    this.closePopup();
    const title = `${route.label}, mile ${checkpoint.mile.toFixed(1)}`;
    // The layer closes the popup itself, so a click on another dot moves it instead of
    // racing MapLibre's own close-on-click.
    this.popup = new Popup({ closeOnClick: false, maxWidth: POPUP_MAX_WIDTH })
      .setLngLat([checkpoint.lng, checkpoint.lat])
      .setDOMContent(popupContent(title, describeCheckpoint(checkpoint, plan.time_zone)))
      .addTo(this.map);
  }

  private closePopup(): void {
    this.popup?.remove();
    this.popup = null;
  }

  private readonly showPointer = (): void => {
    this.map.getCanvas().style.cursor = 'pointer';
  };

  private readonly hidePointer = (): void => {
    this.map.getCanvas().style.cursor = '';
  };
}

/** Reads a clicked feature's properties back, checking their types. */
function toHit(feature: MapGeoJSONFeature): Hit | null {
  const properties: Record<string, unknown> = feature.properties;
  const routeId = properties.routeId;
  const checkpointIndex = properties.checkpointIndex;
  if (typeof routeId !== 'string') {
    return null;
  }
  return typeof checkpointIndex === 'number'
    ? { kind: 'checkpoint', routeId, checkpointIndex }
    : { kind: 'route', routeId };
}
