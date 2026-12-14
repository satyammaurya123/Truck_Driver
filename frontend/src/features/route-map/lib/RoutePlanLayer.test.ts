import type { Map as MapLibreMap } from 'maplibre-gl';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { CLICK_TOLERANCE_PX, PLAN_FIT_PADDING_PX } from '../config';
import { twoRoutePlan } from './fixtures/testPlan';
import {
  CHECKPOINTS_SOURCE_ID,
  CLICKABLE_LAYER_IDS,
  LAYER_IDS,
  ROUTES_SOURCE_ID,
} from './planLayers';
import { RoutePlanLayer } from './RoutePlanLayer';

// Stand-ins for MapLibre's Popup and for the popup's DOM content (tests run without a DOM).
// Hoisted because vi.mock runs before the imports above.
const { FakePopup } = vi.hoisted(() => {
  class FakePopup {
    static created: FakePopup[] = [];
    readonly options: Record<string, unknown>;
    lngLat: unknown = null;
    content: unknown = null;
    removed = false;

    constructor(options: Record<string, unknown>) {
      this.options = options;
      FakePopup.created.push(this);
    }

    setLngLat(lngLat: unknown): this {
      this.lngLat = lngLat;
      return this;
    }

    setDOMContent(content: unknown): this {
      this.content = content;
      return this;
    }

    addTo(): this {
      return this;
    }

    remove(): this {
      this.removed = true;
      return this;
    }
  }
  return { FakePopup };
});

vi.mock('maplibre-gl', () => ({ Popup: FakePopup }));
vi.mock('./popupContent', () => ({
  popupContent: (title: string, rows: unknown) => ({ title, rows }),
}));

interface FakeFeature {
  properties: Record<string, unknown>;
}

type Handler = (event: { point: { x: number; y: number } }) => void;

/** Records what the layer asks of the map, and lets a test click it. */
class FakeMap {
  readonly sources = new Map<
    string,
    { data: unknown; setData: (data: unknown) => Promise<void> }
  >();
  readonly layerIds: string[] = [];
  readonly filters = new Map<string, unknown>();
  readonly fits: unknown[][] = [];
  readonly queries: unknown[][] = [];
  readonly canvas = { style: { cursor: '' } };
  featuresUnderClick: FakeFeature[] = [];
  private readonly handlers = new Map<string, Handler>();

  addSource(id: string, spec: { data: unknown }): void {
    const source = {
      data: spec.data,
      setData: (data: unknown) => {
        source.data = data;
        return Promise.resolve();
      },
    };
    this.sources.set(id, source);
  }

  getSource(id: string) {
    return this.sources.get(id);
  }

  addLayer(layer: { id: string }): void {
    this.layerIds.push(layer.id);
  }

  setFilter(layerId: string, filter: unknown): void {
    this.filters.set(layerId, filter);
  }

  fitBounds(...args: unknown[]): void {
    this.fits.push(args);
  }

  queryRenderedFeatures(...args: unknown[]): FakeFeature[] {
    this.queries.push(args);
    return this.featuresUnderClick;
  }

  getCanvas() {
    return this.canvas;
  }

  on(type: string, layersOrHandler: unknown, handler?: Handler): void {
    const key = handler === undefined ? type : `${type}:layers`;
    this.handlers.set(key, (handler ?? layersOrHandler) as Handler);
  }

  fire(key: string, point = { x: 100, y: 50 }): void {
    this.handlers.get(key)?.({ point });
  }

  dataOf(sourceId: string): { features: unknown[] } {
    return this.sources.get(sourceId)?.data as { features: unknown[] };
  }
}

const DOT_ON_ROUTE_B = { properties: { routeId: 'route-b', checkpointIndex: 1 } };
const LINE_OF_ROUTE_A = { properties: { routeId: 'route-a' } };

function setUp() {
  const map = new FakeMap();
  const onRouteClick = vi.fn<(routeId: string) => void>();
  const layer = new RoutePlanLayer(map as unknown as MapLibreMap, onRouteClick);
  return { map, layer, onRouteClick };
}

function latestPopup(): InstanceType<typeof FakePopup> {
  const popup = FakePopup.created.at(-1);
  if (popup === undefined) {
    throw new Error('No popup was opened.');
  }
  return popup;
}

describe('RoutePlanLayer', () => {
  beforeEach(() => {
    FakePopup.created = [];
  });

  it('adds empty sources and the four layers, bottom to top', () => {
    const { map } = setUp();

    expect(map.dataOf(ROUTES_SOURCE_ID).features).toEqual([]);
    expect(map.dataOf(CHECKPOINTS_SOURCE_ID).features).toEqual([]);
    expect(map.layerIds).toEqual([
      LAYER_IDS.otherRoutes,
      LAYER_IDS.otherCheckpoints,
      LAYER_IDS.selectedRoute,
      LAYER_IDS.selectedCheckpoints,
    ]);
  });

  it('draws every route and checkpoint, then zooms to the trip', () => {
    const { map, layer } = setUp();

    layer.setPlan(twoRoutePlan());

    expect(map.dataOf(ROUTES_SOURCE_ID).features).toHaveLength(2);
    expect(map.dataOf(CHECKPOINTS_SOURCE_ID).features).toHaveLength(6);
    expect(map.fits).toEqual([
      [
        [
          [-100, 40],
          [-98.5, 41],
        ],
        { padding: PLAN_FIT_PADDING_PX },
      ],
    ]);
  });

  it('clears the routes for no plan, without moving the map', () => {
    const { map, layer } = setUp();

    layer.setPlan(null);

    expect(map.dataOf(ROUTES_SOURCE_ID).features).toEqual([]);
    expect(map.fits).toEqual([]);
  });

  it('selects a route by changing filters only', () => {
    const { map, layer } = setUp();
    layer.setPlan(twoRoutePlan());
    const drawnRoutes = map.dataOf(ROUTES_SOURCE_ID);

    layer.select('route-b');

    expect(map.filters.get(LAYER_IDS.selectedRoute)).toEqual(['==', ['get', 'routeId'], 'route-b']);
    expect(map.dataOf(ROUTES_SOURCE_ID)).toBe(drawnRoutes);
  });

  it('opens the popup of a clicked dot and reports its route', () => {
    const { map, layer, onRouteClick } = setUp();
    layer.setPlan(twoRoutePlan());
    map.featuresUnderClick = [DOT_ON_ROUTE_B];

    map.fire('click');

    const popup = latestPopup();
    expect(popup.lngLat).toEqual([-99.5, 41]);
    expect(popup.options).toMatchObject({ closeOnClick: false });
    expect(popup.content).toMatchObject({
      title: 'Route B, mile 25.0',
      rows: expect.arrayContaining([{ label: 'Risk', value: 'Severe, from wind' }]) as unknown,
    });
    expect(onRouteClick).toHaveBeenCalledWith('route-b');
  });

  it('looks for features in a box around the click, so thin lines can be hit', () => {
    const { map } = setUp();

    map.fire('click', { x: 100, y: 50 });

    expect(map.queries).toEqual([
      [
        [
          [100 - CLICK_TOLERANCE_PX, 50 - CLICK_TOLERANCE_PX],
          [100 + CLICK_TOLERANCE_PX, 50 + CLICK_TOLERANCE_PX],
        ],
        { layers: CLICKABLE_LAYER_IDS },
      ],
    ]);
  });

  it('prefers a dot to a line under the same click', () => {
    const { map, layer, onRouteClick } = setUp();
    layer.setPlan(twoRoutePlan());
    map.featuresUnderClick = [LINE_OF_ROUTE_A, DOT_ON_ROUTE_B];

    map.fire('click');

    expect(FakePopup.created).toHaveLength(1);
    expect(onRouteClick).toHaveBeenCalledWith('route-b');
  });

  it('selects a clicked line and closes the open popup', () => {
    const { map, layer, onRouteClick } = setUp();
    layer.setPlan(twoRoutePlan());
    map.featuresUnderClick = [DOT_ON_ROUTE_B];
    map.fire('click');

    map.featuresUnderClick = [LINE_OF_ROUTE_A];
    map.fire('click');

    expect(latestPopup().removed).toBe(true);
    expect(onRouteClick).toHaveBeenLastCalledWith('route-a');
  });

  it('closes the popup on a click on empty map, without reporting a route', () => {
    const { map, layer, onRouteClick } = setUp();
    layer.setPlan(twoRoutePlan());
    map.featuresUnderClick = [DOT_ON_ROUTE_B];
    map.fire('click');

    map.featuresUnderClick = [];
    map.fire('click');

    expect(latestPopup().removed).toBe(true);
    expect(onRouteClick).toHaveBeenCalledTimes(1);
  });

  it('closes the popup when a new plan arrives, and on destroy', () => {
    const { map, layer } = setUp();
    layer.setPlan(twoRoutePlan());
    map.featuresUnderClick = [DOT_ON_ROUTE_B];
    map.fire('click');
    layer.setPlan(twoRoutePlan());
    expect(latestPopup().removed).toBe(true);

    map.fire('click');
    layer.destroy();

    expect(latestPopup().removed).toBe(true);
  });

  it('opens no popup for a dot that is not in the current plan', () => {
    const { map, layer } = setUp();
    layer.setPlan(twoRoutePlan());
    map.featuresUnderClick = [{ properties: { routeId: 'route-x', checkpointIndex: 0 } }];

    map.fire('click');

    expect(FakePopup.created).toEqual([]);
  });

  it('shows a pointer over anything clickable', () => {
    const { map } = setUp();

    map.fire('mouseenter:layers');
    expect(map.canvas.style.cursor).toBe('pointer');

    map.fire('mouseleave:layers');
    expect(map.canvas.style.cursor).toBe('');
  });
});
