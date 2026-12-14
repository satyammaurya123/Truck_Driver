/**
 * PLACEHOLDER COLORS: the owner designs the final UI and will replace these.
 *
 * Lines and dots on a map cannot be drawn without a color, so the map's colors live here,
 * in one file. The risk colors only need to be told apart and to read from safe to
 * dangerous; the popups, the legend and the route summaries also say each level in words.
 */
import type { RiskLevel } from '@/features/trip-planner';

export const RISK_COLORS: Record<RiskLevel, string> = {
  low: '#1a9641',
  moderate: '#f2c12e',
  high: '#f07f19',
  severe: '#d7191c',
  no_travel: '#6a0d83',
  unknown: '#8c8c8c',
};

export const ROUTE_COLOR = '#6b6b6b';
export const SELECTED_ROUTE_COLOR = '#1f5fbf';

/** A ring around each dot, so a dot stays visible on any part of the base map. */
export const DOT_OUTLINE_COLOR = '#ffffff';

/**
 * How solid the heatmap's squares are, from 0 (invisible) to 1 (hides the map beneath).
 * Low enough that roads and place names show through. The squares use `RISK_COLORS`, so
 * a square and a dot with the same level have the same color.
 */
export const HEATMAP_OPACITY = 0.35;
