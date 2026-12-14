import type { Map as MapLibreMap } from 'maplibre-gl';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { twoCellHeatmap } from './fixtures/testPlan';
import { HeatmapLayer } from './HeatmapLayer';
import { HEATMAP_LAYER_ID, HEATMAP_SOURCE_ID, heatmapColor } from './heatmapLayers';
import { LAYER_IDS } from './planLayers';

/** Records what the layer asks of the map. */
class FakeMap {
  readonly sources = new Map<
    string,
    { data: unknown; setData: (data: unknown) => Promise<void> }
  >();
  readonly layers: { id: string; beforeId: string | undefined }[] = [];
  readonly paintChanges: unknown[][] = [];
  readonly layoutChanges: unknown[][] = [];
  dataSends = 0;

  addSource(id: string, spec: { data: unknown }): void {
    const source = {
      data: spec.data,
      setData: (data: unknown) => {
        source.data = data;
        this.dataSends += 1;
        return Promise.resolve();
      },
    };
    this.sources.set(id, source);
  }

  getSource(id: string) {
    return this.sources.get(id);
  }

  addLayer(layer: { id: string }, beforeId?: string): void {
    this.layers.push({ id: layer.id, beforeId });
  }

  setPaintProperty(...args: unknown[]): void {
    this.paintChanges.push(args);
  }

  setLayoutProperty(...args: unknown[]): void {
    this.layoutChanges.push(args);
  }

  dataOf(sourceId: string): { features: unknown[] } {
    return this.sources.get(sourceId)?.data as { features: unknown[] };
  }
}

/** Stands in for the browser's animation frames (tests run in Node), and runs them on demand. */
class FakeFrames {
  private readonly waiting = new Map<number, FrameRequestCallback>();
  private lastId = 0;

  readonly request = (callback: FrameRequestCallback): number => {
    this.lastId += 1;
    this.waiting.set(this.lastId, callback);
    return this.lastId;
  };

  readonly cancel = (id: number): void => {
    this.waiting.delete(id);
  };

  get waitingCount(): number {
    return this.waiting.size;
  }

  runNext(): void {
    const callbacks = [...this.waiting.values()];
    this.waiting.clear();
    for (const callback of callbacks) {
      callback(0);
    }
  }
}

let frames: FakeFrames;

function setUp() {
  const map = new FakeMap();
  const layer = new HeatmapLayer(map as unknown as MapLibreMap);
  return { map, layer };
}

describe('HeatmapLayer', () => {
  beforeEach(() => {
    frames = new FakeFrames();
    vi.stubGlobal('requestAnimationFrame', frames.request);
    vi.stubGlobal('cancelAnimationFrame', frames.cancel);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('adds an empty source and one layer, beneath the lowest route layer', () => {
    const { map } = setUp();

    expect(map.dataOf(HEATMAP_SOURCE_ID).features).toEqual([]);
    expect(map.layers).toEqual([{ id: HEATMAP_LAYER_ID, beforeId: LAYER_IDS.otherRoutes }]);
  });

  it('draws a square per cell, then colors hour 0 on the next frame', () => {
    const { map, layer } = setUp();
    const heatmap = twoCellHeatmap();

    layer.setHeatmap(heatmap);
    expect(map.dataOf(HEATMAP_SOURCE_ID).features).toHaveLength(2);
    expect(map.paintChanges).toEqual([]);

    frames.runNext();
    expect(map.paintChanges).toEqual([
      [HEATMAP_LAYER_ID, 'fill-color', heatmapColor(heatmap.levels, 0)],
    ]);
  });

  it('changes only the color rule for a new hour: the squares are not sent again', () => {
    const { map, layer } = setUp();
    const heatmap = twoCellHeatmap();
    layer.setHeatmap(heatmap);
    frames.runNext();
    const drawnSquares = map.dataOf(HEATMAP_SOURCE_ID);

    layer.setHour(30);
    frames.runNext();

    expect(map.paintChanges.at(-1)).toEqual([
      HEATMAP_LAYER_ID,
      'fill-color',
      heatmapColor(heatmap.levels, 30),
    ]);
    expect(map.dataOf(HEATMAP_SOURCE_ID)).toBe(drawnSquares);
    expect(map.dataSends).toBe(1);
  });

  it('changes the color at most once a frame, to the latest hour', () => {
    const { map, layer } = setUp();
    const heatmap = twoCellHeatmap();
    layer.setHeatmap(heatmap);

    layer.setHour(1);
    layer.setHour(2);
    layer.setHour(3);
    expect(frames.waitingCount).toBe(1);
    frames.runNext();

    expect(map.paintChanges).toEqual([
      [HEATMAP_LAYER_ID, 'fill-color', heatmapColor(heatmap.levels, 3)],
    ]);
  });

  it('clears the squares for no heatmap', () => {
    const { map, layer } = setUp();
    layer.setHeatmap(twoCellHeatmap());

    layer.setHeatmap(null);

    expect(map.dataOf(HEATMAP_SOURCE_ID).features).toEqual([]);
  });

  it('hides and shows the layer', () => {
    const { map, layer } = setUp();

    layer.setVisible(false);
    layer.setVisible(true);

    expect(map.layoutChanges).toEqual([
      [HEATMAP_LAYER_ID, 'visibility', 'none'],
      [HEATMAP_LAYER_ID, 'visibility', 'visible'],
    ]);
  });

  it('drops a waiting color change on destroy, so a removed map is not touched', () => {
    const { map, layer } = setUp();
    layer.setHour(12);

    layer.destroy();
    frames.runNext();

    expect(map.paintChanges).toEqual([]);
  });
});
