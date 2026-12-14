import type { BaseMapOptions } from './types';

/**
 * OpenFreeMap's "Liberty" style: free OpenStreetMap vector tiles, with no key and no
 * request limit. MapLibre shows its credit (OpenFreeMap, OpenMapTiles, OpenStreetMap)
 * automatically, from the tile source.
 */
const BASE_MAP_STYLE_URL = 'https://tiles.openfreemap.org/styles/liberty';

/** The contiguous United States as [west, south] and [east, north] corners, in degrees. */
const CONTIGUOUS_US_BOUNDS: [[number, number], [number, number]] = [
  [-124.8, 24.4],
  [-66.9, 49.4],
];

/** Space between the country and the map edge when the map first opens. */
const INITIAL_VIEW_PADDING_PX = 24;

/** Open-Meteo's licence (CC BY 4.0) asks for this link wherever its data is shown. */
const OPEN_METEO_ATTRIBUTION =
  '<a href="https://open-meteo.com/" target="_blank" rel="noopener noreferrer">Weather data by Open-Meteo.com</a>';

export const BASE_MAP_OPTIONS: BaseMapOptions = {
  style: BASE_MAP_STYLE_URL,
  bounds: CONTIGUOUS_US_BOUNDS,
  fitBoundsOptions: { padding: INITIAL_VIEW_PADDING_PX },
  attributionControl: { customAttribution: OPEN_METEO_ATTRIBUTION },
};
