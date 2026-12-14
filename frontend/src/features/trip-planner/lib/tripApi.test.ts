import { afterEach, describe, expect, it, vi } from 'vitest';

import { API_BASE_URL } from '@/shared/api/config';

import recordedPlan from './fixtures/tripPlan.json';
import { planTrip, searchPlaces } from './tripApi';

function stubFetch(body: unknown) {
  const fetchMock = vi.fn<typeof fetch>(() =>
    Promise.resolve(new Response(JSON.stringify(body), { status: 200 })),
  );
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

describe('tripApi', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('posts the trip to the plan endpoint', async () => {
    const fetchMock = stubFetch(recordedPlan);
    const request = {
      origin: { label: 'Chicago, IL', lat: 41.8781, lng: -87.6298 },
      destination: { label: 'Denver, CO', lat: 39.7392, lng: -104.9903 },
      departure_local: '2026-12-13T06:00',
      load_weight_lb: 34_000,
      sample_interval_miles: 25 as const,
    };

    const plan = await planTrip(request);

    const [url, init] = fetchMock.mock.calls[0] ?? [];
    expect(url).toBe(`${API_BASE_URL}/api/trips/plan`);
    expect(init?.method).toBe('POST');
    const sentBody: unknown = typeof init?.body === 'string' ? JSON.parse(init.body) : undefined;
    expect(sentBody).toEqual(request);
    expect(plan.recommended_route_id).toBe('route-a');
  });

  it('encodes the search text and returns the places', async () => {
    const places = [
      {
        label: 'San José, CA, United States',
        lat: 37.33,
        lng: -121.89,
        time_zone: 'America/Los_Angeles',
      },
    ];
    const fetchMock = stubFetch({ places });

    const found = await searchPlaces('San José & co');

    const [url] = fetchMock.mock.calls[0] ?? [];
    expect(url).toBe(`${API_BASE_URL}/api/geocode?q=San+Jos%C3%A9+%26+co`);
    expect(found).toEqual(places);
  });
});
