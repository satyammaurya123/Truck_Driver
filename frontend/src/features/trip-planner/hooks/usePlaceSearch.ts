import { skipToken, useQuery } from '@tanstack/react-query';

import { MIN_SEARCH_CHARS, SEARCH_DEBOUNCE_MS } from '../config';
import { searchPlaces } from '../lib/tripApi';
import type { Place } from '../types';
import { useDebouncedValue } from './useDebouncedValue';

export interface PlaceSearch {
  places: Place[];
  isSearching: boolean;
  /** The search finished and found nothing. */
  foundNothing: boolean;
  error: Error | null;
}

/**
 * US places for the text in an address field, searched after typing pauses.
 *
 * TanStack Query keeps each answer, so going back to earlier text costs no call, and it
 * cancels a search that newer text has replaced (the signal reaches fetch).
 */
export function usePlaceSearch(text: string, chosen: Place | null): PlaceSearch {
  const query = useDebouncedValue(text.trim(), SEARCH_DEBOUNCE_MS);
  // No search for too little text, or for the label of the place just chosen.
  const shouldSearch = query.length >= MIN_SEARCH_CHARS && query !== chosen?.label;

  const result = useQuery({
    queryKey: ['places', query],
    queryFn: shouldSearch ? ({ signal }) => searchPlaces(query, signal) : skipToken,
    // Where a place is does not change during a visit.
    staleTime: Infinity,
    // Keep the last list on screen while the next one loads, so it does not flicker.
    placeholderData: (previous) => previous,
  });

  if (!shouldSearch) {
    return { places: [], isSearching: false, foundNothing: false, error: null };
  }
  const places = result.data ?? [];
  return {
    places,
    isSearching: result.isFetching,
    foundNothing: result.isSuccess && !result.isPlaceholderData && places.length === 0,
    error: result.error,
  };
}
