import { Map as MapLibreMap } from 'maplibre-gl';

import type { BaseMapOptions, MapStatus } from '../types';

type StatusListener = () => void;

/**
 * Owns one MapLibre map: creates it in a container, tracks whether it loaded, and
 * removes it.
 *
 * A MapLibre map is a mutable object that draws with WebGL outside React, so it is not
 * kept in React state. Components read the status through `subscribe` and `getStatus`,
 * the pair `useSyncExternalStore` expects. Routes and the heatmap will be drawn through
 * this class too, so moving the time slider changes map data without re-rendering React.
 */
export class MapController {
  private readonly options: BaseMapOptions;
  private readonly listeners = new Set<StatusListener>();
  private map: MapLibreMap | null = null;
  private status: MapStatus = 'loading';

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
    this.map?.remove();
    this.map = null;
  }

  /** Calls the listener on every status change. Returns a function that stops it. */
  readonly subscribe = (listener: StatusListener): (() => void) => {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  };

  readonly getStatus = (): MapStatus => this.status;

  private setStatus(status: MapStatus): void {
    if (status === this.status) {
      return;
    }
    this.status = status;
    for (const listener of this.listeners) {
      listener();
    }
  }
}
