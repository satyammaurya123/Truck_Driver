import { useEffect, useState, useSyncExternalStore, type RefObject } from 'react';

import { MapController } from '../lib/MapController';
import type { BaseMapOptions, MapStatus } from '../types';

/**
 * Shows a map in the container while the component is mounted, and returns its status.
 * `options` is read once, on the first render.
 */
export function useMapController(
  containerRef: RefObject<HTMLElement | null>,
  options: BaseMapOptions,
): MapStatus {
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

  return useSyncExternalStore(controller.subscribe, controller.getStatus);
}
