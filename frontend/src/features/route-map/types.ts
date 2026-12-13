import type { MapOptions } from 'maplibre-gl';

/** Where the map is in its life: waiting for the base map, showing it, or unable to show it. */
export type MapStatus = 'loading' | 'ready' | 'failed';

/** Map settings except the container, which is the rendered element. */
export type BaseMapOptions = Omit<MapOptions, 'container'>;

/** Called with a route's id when the driver clicks its line or one of its dots. */
export type RouteSelectListener = (routeId: string) => void;
