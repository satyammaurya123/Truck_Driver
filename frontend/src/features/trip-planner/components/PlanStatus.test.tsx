import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';

import { oneRoutePlan, threeRoutePlan } from '../lib/fixtures/plans';
import { PlanStatus } from './PlanStatus';

describe('PlanStatus', () => {
  it('says the plan is being made', () => {
    expect(renderToStaticMarkup(<PlanStatus isPlanning plan={null} />)).toContain(
      'Planning routes and checking the weather…',
    );
  });

  it('gives the route count and the recommended route', () => {
    expect(renderToStaticMarkup(<PlanStatus isPlanning={false} plan={oneRoutePlan()} />)).toBe(
      '<p role="status">1 route planned. Route A is recommended.</p>',
    );
  });

  it('says so when no route is recommended', () => {
    const plan = { ...threeRoutePlan(), recommended_route_id: null, ranked_route_ids: [] };

    expect(renderToStaticMarkup(<PlanStatus isPlanning={false} plan={plan} />)).toContain(
      '3 routes planned. No route is recommended.',
    );
  });

  it('is an empty live region before any plan', () => {
    expect(renderToStaticMarkup(<PlanStatus isPlanning={false} plan={null} />)).toBe(
      '<p role="status"></p>',
    );
  });
});
