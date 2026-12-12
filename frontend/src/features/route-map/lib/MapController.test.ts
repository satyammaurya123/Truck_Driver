import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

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

vi.mock('maplibre-gl', () => ({ Map: FakeMap }));

const OPTIONS = { style: 'https://tiles.example.test/style.json' };
// The fake map never touches the DOM, so any object can stand in for the container.
const CONTAINER = {} as HTMLElement;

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
