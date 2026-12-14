import { apiClient } from '@/shared/api';

import { PLAN_TIMEOUT_MS } from '../config';
import type { Place, TripPlan, TripRequest } from '../types';
import { placeSearchSchema, tripPlanSchema } from './schemas';

/** Routes, checkpoint risk and a recommendation for one trip. */
export function planTrip(request: TripRequest, signal?: AbortSignal): Promise<TripPlan> {
  return apiClient.post('/api/trips/plan', request, tripPlanSchema, {
    signal,
    timeoutMs: PLAN_TIMEOUT_MS,
  });
}

/** Up to 5 US places for an address field. */
export async function searchPlaces(query: string, signal?: AbortSignal): Promise<Place[]> {
  const params = new URLSearchParams({ q: query });
  const answer = await apiClient.get(`/api/geocode?${params.toString()}`, placeSearchSchema, {
    signal,
  });
  return answer.places;
}
