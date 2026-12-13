import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { twoRoutePlan } from './fixtures/testPlan';
import { MapController } from './MapController';

// A stand-in for MapLibre's Map: it records its options and lets a test fire events.
// Hoisted because vi.mock runs before the imports above.
const { FakeMap } = vi.hoisted(() => {
  interface FakeMapEvent {
    error?: Error;
  }
  type Handler = (event: FakeMapEvent) => void;

  class FakeMap {
    static created: FakeMap[] = [];
    static failToCreate = false;

    readonly options: Record<string, unknown>;
    removed = false;
    private readonly handlers: Record<string, Handler[]> = {};

    constructor(options: Record<string, unknown>) {
      if (FakeMap.failToCreate) {
        throw new Error('Failed to initialize WebGL');
      }
      this.options = options;
      FakeMap.created.push(this);
    }

    on(type: string, handler: Handler): this {
      (this.handlers[type] ??= []).push(handler);
      return this;
    }

    once(type: string, handler: Handler): this {
      return this.on(type, handler);
    }

    remove(): void {
      this.removed = true;
    }

    fire(type: string, event: FakeMapEvent = {}): void {
      for (const handler of this.handlers[type] ?? []) {
        handler(event);
      }
    }
  }

  return { FakeMap };
});

// A stand-in for the plan layer, which has its own tests: it records what it was asked.
const { FakePlanLayer } = vi.hoisted(() => {
  class FakePlanLayer {
    static created: FakePlanLayer[] = [];
    readonly onRouteClick: (routeId: string) => void;
    plans: unknown[] = [];
    selections: (string | null)[] = [];
    destroyed = false;

    constructor(_map: unknown, onRouteClick: (routeId: string) => void) {
      this.onRouteClick = onRouteClick;
      FakePlanLayer.created.push(this);
    }

    setPlan(plan: unknown): void {
      this.plans.push(plan);
    }

    select(routeId: string | null): void {
      this.selections.push(routeId);
    }

    destroy(): void {
      this.destroyed = true;
    }
  }
  return { FakePlanLayer };
});

vi.mock('maplibre-gl', () => ({ Map: FakeMap }));
vi.mock('./RoutePlanLayer', () => ({ RoutePlanLayer: FakePlanLayer }));

const OPTIONS = { style: 'https://tiles.example.test/style.json' };
// The fake map never touches the DOM, so any object can stand in for the container.
const CONTAINER = {} as HTMLElement;

function latestPlanLayer(): InstanceType<typeof FakePlanLayer> {
  const layer = FakePlanLayer.created.at(-1);
  if (layer === undefined) {
    throw new Error('No plan layer was created.');
  }
  return layer;
}

function latestMap(): InstanceType<typeof FakeMap> {
  const map = FakeMap.created.at(-1);
  if (map === undefined) {
    throw new Error('No map was created.');
  }
  return map;
}

describe('MapController', () => {
  beforeEach(() => {
    FakeMap.created = [];
    FakePlanLayer.created = [];
    FakeMap.failToCreate = false;
    vi.spyOn(console, 'error').mockImplementation(() => undefined);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('creates the map in the container with the given options', () => {
    new MapController(OPTIONS).mount(CONTAINER);

    expect(latestMap().options).toEqual({ ...OPTIONS, container: CONTAINER });
  });

  it('is loading until the map loads, then ready', () => {
    const controller = new MapController(OPTIONS);
    controller.mount(CONTAINER);
    expect(controller.getStatus()).toBe('loading');

    latestMap().fire('load');

    expect(controller.getStatus()).toBe('ready');
  });

  it('notifies subscribers of each change until they unsubscribe', () => {
    const controller = new MapController(OPTIONS);
    const listener = vi.fn();
    const unsubscribe = controller.subscribe(listener);
    controller.mount(CONTAINER);

    latestMap().fire('load');
    expect(listener).toHaveBeenCalledTimes(1);

    unsubscribe();
    latestMap().fire('error', { error: new Error('tile failed') });
    controller.destroy();
    controller.mount(CONTAINER);
    expect(listener).toHaveBeenCalledTimes(1);
  });

  it('fails when the map errors before it loads', () => {
    const controller = new MapController(OPTIONS);
    controller.mount(CONTAINER);

    latestMap().fire('error', { error: new Error('style download failed') });

    expect(controller.getStatus()).toBe('failed');
  });

  it('recovers when the map loads after an early error', () => {
    const controller = new MapController(OPTIONS);
    controller.mount(CONTAINER);

    latestMap().fire('error', { error: new Error('one tile failed') });
    latestMap().fire('load');

    expect(controller.getStatus()).toBe('ready');
  });

  it('stays ready when a tile fails after the map loaded', () => {
    const controller = new MapController(OPTIONS);
    controller.mount(CONTAINER);
    latestMap().fire('load');

    latestMap().fire('error', { error: new Error('one tile failed') });

    expect(controller.getStatus()).toBe('ready');
  });

  it('fails when the browser cannot create the map', () => {
    FakeMap.failToCreate = true;
    const controller = new MapController(OPTIONS);

    controller.mount(CONTAINER);

    expect(controller.getStatus()).toBe('failed');
  });

  it('removes the map on destroy and can mount again, as Strict Mode does', () => {
    const controller = new MapController(OPTIONS);
    controller.mount(CONTAINER);
    latestMap().fire('load');
    const firstMap = latestMap();

    controller.destroy();
    controller.mount(CONTAINER);

    expect(firstMap.removed).toBe(true);
    expect(FakeMap.created).toHaveLength(2);
    expect(controller.getStatus()).toBe('loading');
  });
});

describe('MapController with a plan', () => {
  beforeEach(() => {
    FakeMap.created = [];
    FakePlanLayer.created = [];
  });

  it('draws a plan that arrived before the map loaded, once it loads', () => {
    const controller = new MapController(OPTIONS);
    controller.mount(CONTAINER);
    const plan = twoRoutePlan();

    controller.showPlan(plan);
    controller.selectRoute('route-a');
    expect(FakePlanLayer.created).toEqual([]);
    latestMap().fire('load');

    expect(latestPlanLayer().plans).toEqual([plan]);
    expect(latestPlanLayer().selections).toEqual(['route-a']);
  });

  it('passes later plans and selections straight to the plan layer', () => {
    const controller = new MapController(OPTIONS);
    controller.mount(CONTAINER);
    latestMap().fire('load');
    const plan = twoRoutePlan();

    controller.showPlan(plan);
    controller.selectRoute('route-b');

    expect(latestPlanLayer().plans).toEqual([null, plan]);
    expect(latestPlanLayer().selections).toEqual([null, 'route-b']);
  });

  it('tells subscribers which route was clicked, until they unsubscribe', () => {
    const controller = new MapController(OPTIONS);
    controller.mount(CONTAINER);
    latestMap().fire('load');
    const listener = vi.fn();
    const unsubscribe = controller.onRouteSelect(listener);

    latestPlanLayer().onRouteClick('route-b');
    unsubscribe();
    latestPlanLayer().onRouteClick('route-a');

    expect(listener.mock.calls).toEqual([['route-b']]);
  });

  it('draws the plan again on a new map, as after a Strict Mode remount', () => {
    const controller = new MapController(OPTIONS);
    controller.mount(CONTAINER);
    latestMap().fire('load');
    const plan = twoRoutePlan();
    controller.showPlan(plan);
    const firstLayer = latestPlanLayer();

    controller.destroy();
    controller.mount(CONTAINER);
    latestMap().fire('load');

    expect(firstLayer.destroyed).toBe(true);
    expect(latestPlanLayer()).not.toBe(firstLayer);
    expect(latestPlanLayer().plans).toEqual([plan]);
  });
});
