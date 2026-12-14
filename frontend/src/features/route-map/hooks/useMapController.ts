import { useEffect, useState, useSyncExternalStore, type RefObject } from 'react';

import { MapController } from '../lib/MapController';
import type { BaseMapOptions, MapStatus } from '../types';

export interface MapHandle {
  controller: MapController;
  status: MapStatus;
}

/**
 * Shows a map in the container while the component is mounted. Returns the controller,
 * to hand it data, and the map's status. `options` is read once, on the first render.
 */
export function useMapController(
  containerRef: RefObject<HTMLElement | null>,
  options: BaseMapOptions,
): MapHandle {
  // One controller per component, kept across renders.
  const [controller] = useState(() => new MapController(options));

  useEffect(() => {
    const container = containerRef.current;
    if (container === null) {
      return;
    }
    controller.mount(container);
    // Strict Mode in development unmounts and mounts again; the controller supports that.
    return () => {
      controller.destroy();
    };
  }, [controller, containerRef]);

  const status = useSyncExternalStore(controller.subscribe, controller.getStatus);
  return { controller, status };
}
