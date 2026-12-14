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

/**
 * HERE's platform terms (section 8.a) ask for HERE's copyright notice on its results, and
 * for HERE and non-HERE content to be told apart (section 2.a). The routes and the address
 * suggestions come from HERE; the base map does not.
 */
const HERE_ATTRIBUTION = `Routes and places © ${String(new Date().getFullYear())} HERE`;

export const BASE_MAP_OPTIONS: BaseMapOptions = {
  style: BASE_MAP_STYLE_URL,
  bounds: CONTIGUOUS_US_BOUNDS,
  fitBoundsOptions: { padding: INITIAL_VIEW_PADDING_PX },
  attributionControl: { customAttribution: [OPEN_METEO_ATTRIBUTION, HERE_ATTRIBUTION] },
};

/** Space between the trip and the map edge when the map zooms to a new plan. */
export const PLAN_FIT_PADDING_PX = 48;

/** How far from a line or dot a click still hits it: lines are thin, and fingers are wide. */
export const CLICK_TOLERANCE_PX = 6;

export const ROUTE_LINE_WIDTH_PX = 3;
export const SELECTED_ROUTE_LINE_WIDTH_PX = 6;
export const CHECKPOINT_RADIUS_PX = 3;
export const SELECTED_CHECKPOINT_RADIUS_PX = 6;
export const DOT_OUTLINE_WIDTH_PX = 1;

/** The popup's widest size, as a CSS length. */
export const POPUP_MAX_WIDTH = '18rem';
