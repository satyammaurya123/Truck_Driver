import { Map as MapLibreMap } from 'maplibre-gl';

import type { Heatmap, TripPlan } from '@/features/trip-planner';

import type { BaseMapOptions, MapStatus, RouteSelectListener } from '../types';
import { HeatmapLayer } from './HeatmapLayer';
import { RoutePlanLayer } from './RoutePlanLayer';

type StatusListener = () => void;

/**
 * Owns one MapLibre map: creates it in a container, tracks whether it loaded, draws the
 * plan and the heatmap on it, and removes it.
 *
 * A MapLibre map is a mutable object that draws with WebGL outside React, so it is not
 * kept in React state. Components read the status through `subscribe` and `getStatus`,
 * the pair `useSyncExternalStore` expects, and hand over the plan, the selection and the
 * heatmap through `showPlan`, `selectRoute`, `showHeatmap`, `setHeatmapHour` and
 * `setHeatmapVisible`. New data changes the map without re-rendering React.
 *
 * The controller remembers all of these. What arrives before the base map has loaded, or
 * before a map created again by Strict Mode loads, is drawn once it loads.
 */
export class MapController {
  private readonly options: BaseMapOptions;
  private readonly statusListeners = new Set<StatusListener>();
  private readonly routeSelectListeners = new Set<RouteSelectListener>();
  private map: MapLibreMap | null = null;
  private planLayer: RoutePlanLayer | null = null;
  private heatmapLayer: HeatmapLayer | null = null;
  private status: MapStatus = 'loading';
  private plan: TripPlan | null = null;
  private selectedRouteId: string | null = null;
  private heatmap: Heatmap | null = null;
  private heatmapHour = 0;
  private heatmapVisible = true;

  /** Cheap: the map itself is created in `mount`, so a discarded controller costs nothing. */
  constructor(options: BaseMapOptions) {
    this.options = options;
  }

  /** Creates the map inside the container. Call `destroy` before mounting again. */
  mount(container: HTMLElement): void {
    this.setStatus('loading');
    let map: MapLibreMap;
    try {
      map = new MapLibreMap({ ...this.options, container });
    } catch (error) {
      // MapLibre throws when the browser cannot give it a WebGL context.
      console.error('The map could not start.', error);
      this.setStatus('failed');
      return;
    }
    map.once('load', () => {
      // Layers can be added only once the base map's style has loaded.
      this.addLayers(map);
      this.setStatus('ready');
    });
    map.on('error', (event) => {
      console.error('Map error.', event.error);
      // Before the first load, an error (such as the style not downloading) leaves
      // nothing to show. After it, one failed tile leaves the rest of the map usable.
      if (this.status === 'loading') {
        this.setStatus('failed');
      }
    });
    this.map = map;
  }

  /** Removes the map and frees its WebGL context. */
  destroy(): void {
    this.planLayer?.destroy();
    this.planLayer = null;
    this.heatmapLayer?.destroy();
    this.heatmapLayer = null;
    this.map?.remove();
    this.map = null;
  }

  /** Draws the plan and zooms to it. Null clears the routes. */
  showPlan(plan: TripPlan | null): void {
    this.plan = plan;
    this.planLayer?.setPlan(plan);
  }

  /** Highlights one route. Null highlights none. */
  selectRoute(routeId: string | null): void {
    this.selectedRouteId = routeId;
    this.planLayer?.select(routeId);
  }

  /** Draws the heatmap's squares. Null clears them. */
  showHeatmap(heatmap: Heatmap | null): void {
    this.heatmap = heatmap;
    this.heatmapLayer?.setHeatmap(heatmap);
  }

  /** Colors the heatmap by the risk at departure + `hour` hours, 0 to 48. */
  setHeatmapHour(hour: number): void {
    this.heatmapHour = hour;
    this.heatmapLayer?.setHour(hour);
  }

  setHeatmapVisible(visible: boolean): void {
    this.heatmapVisible = visible;
    this.heatmapLayer?.setVisible(visible);
  }

  /** Calls the listener when the driver clicks a route on the map. Returns a function that stops it. */
  readonly onRouteSelect = (listener: RouteSelectListener): (() => void) => {
    this.routeSelectListeners.add(listener);
    return () => {
      this.routeSelectListeners.delete(listener);
    };
  };

  /** Calls the listener on every status change. Returns a function that stops it. */
  readonly subscribe = (listener: StatusListener): (() => void) => {
    this.statusListeners.add(listener);
    return () => {
      this.statusListeners.delete(listener);
    };
  };

  readonly getStatus = (): MapStatus => this.status;

  /** Adds the layers to a loaded map, and draws what the controller remembers. */
  private addLayers(map: MapLibreMap): void {
    this.planLayer = new RoutePlanLayer(map, this.notifyRouteSelect);
    this.planLayer.setPlan(this.plan);
    this.planLayer.select(this.selectedRouteId);
    // After the plan layer: the heatmap is placed beneath the plan's lowest layer.
    this.heatmapLayer = new HeatmapLayer(map);
    this.heatmapLayer.setHeatmap(this.heatmap);
    this.heatmapLayer.setHour(this.heatmapHour);
    this.heatmapLayer.setVisible(this.heatmapVisible);
  }

  private readonly notifyRouteSelect = (routeId: string): void => {
    for (const listener of this.routeSelectListeners) {
      listener(routeId);
    }
  };

  private setStatus(status: MapStatus): void {
    if (status === this.status) {
      return;
    }
    this.status = status;
    for (const listener of this.statusListeners) {
      listener();
    }
  }
}
