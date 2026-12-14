import { describe, expect, it } from 'vitest';

// Made by the back end's real view and serializers, with fake providers
// (docs/ARCHITECTURE.md, "Tests").
import recordedPlan from './fixtures/tripPlan.json';
import { placeSearchSchema, tripPlanSchema } from './schemas';

type RecordedPlan = typeof recordedPlan;
type RecordedRoute = RecordedPlan['routes'][number];

/** A deep copy of the recorded plan, so each test can change it freely. */
function recorded(): RecordedPlan {
  return structuredClone(recordedPlan);
}

function firstRoute(plan: RecordedPlan): RecordedRoute {
  const route = plan.routes[0];
  if (route === undefined) {
    throw new Error('The recorded plan has no route.');
  }
  return route;
}

function checkpointAt(route: RecordedRoute, index: number): RecordedRoute['checkpoints'][number] {
  const checkpoint = route.checkpoints[index];
  if (checkpoint === undefined) {
    throw new Error(`The recorded route has no checkpoint ${String(index)}.`);
  }
  return checkpoint;
}

describe('tripPlanSchema', () => {
  it("accepts the back end's real answer", () => {
    const plan = tripPlanSchema.parse(recorded());

    expect(plan.time_zone).toBe('America/Chicago');
    expect(plan.routes[0]?.geometry[0]).toEqual([-100, 40]);
    expect(plan.routes[0]?.checkpoints[0]?.risk_level).toBe('low');
  });

  it('accepts the values the back end may leave empty', () => {
    const plan = recorded();
    const route = firstRoute(plan);
    Object.assign(checkpointAt(route, 0), {
      weather: null,
      risk_level: 'unknown',
      deciding_factor: null,
    });
    Object.assign(checkpointAt(route, 1).weather, { wind_gust_mph: null, snow_in_per_hr: null });
    Object.assign(route, { average_risk: null });
    Object.assign(plan, { recommended_route_id: null });

    expect(tripPlanSchema.safeParse(plan).success).toBe(true);
  });

  it('refuses a risk level the app does not know', () => {
    const plan = recorded();
    Object.assign(checkpointAt(firstRoute(plan), 0), { risk_level: 'extreme' });

    expect(tripPlanSchema.safeParse(plan).success).toBe(false);
  });

  it('refuses miles by level that miss a level', () => {
    const plan = recorded();
    const route = firstRoute(plan);
    const milesByLevel: Partial<RecordedRoute['miles_by_level']> = { ...route.miles_by_level };
    delete milesByLevel.unknown;
    Object.assign(route, { miles_by_level: milesByLevel });

    expect(tripPlanSchema.safeParse(plan).success).toBe(false);
  });

  it('refuses a time that is not UTC', () => {
    const plan = { ...recorded(), departure_utc: '2026-12-13T06:00:00-06:00' };

    expect(tripPlanSchema.safeParse(plan).success).toBe(false);
  });

  it('accepts the heatmap: level numbers for 49 hours from departure', () => {
    const heatmap = tripPlanSchema.parse(recorded()).heatmap;

    expect(heatmap?.start_utc).toBe('2026-12-13T12:00:00Z');
    expect(heatmap?.hour_count).toBe(49);
    expect(heatmap?.levels).toEqual(['low', 'moderate', 'high', 'severe', 'no_travel', 'unknown']);
    expect(heatmap?.cells[0]?.hours).toHaveLength(49);
  });

  it('accepts a plan without a heatmap (trip too long)', () => {
    const plan = { ...recorded(), heatmap: null };

    expect(tripPlanSchema.safeParse(plan).success).toBe(true);
  });

  it('refuses a heatmap hour that is not a whole number', () => {
    const plan = recorded();
    plan.heatmap.cells[0]?.hours.splice(0, 1, 0.5);

    expect(tripPlanSchema.safeParse(plan).success).toBe(false);
  });

  it('refuses a heatmap level the app does not know', () => {
    const plan = recorded();
    plan.heatmap.levels.splice(0, 1, 'extreme');

    expect(tripPlanSchema.safeParse(plan).success).toBe(false);
  });
});

describe('placeSearchSchema', () => {
  it('accepts the address search answer', () => {
    const denver = { label: 'Denver, CO', lat: 39.74, lng: -104.99, time_zone: 'America/Denver' };
    const answer = { places: [denver, { ...denver, label: 'Nowhere', time_zone: null }] };

    expect(placeSearchSchema.parse(answer)).toEqual(answer);
  });
});
