import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';

import { threeRoutePlan } from '../lib/fixtures/plans';
import type { TripPlan } from '../types';
import { RouteSummaries } from './RouteSummaries';

function render(plan: TripPlan, selectedRouteId: string | null): string {
  return renderToStaticMarkup(
    <RouteSummaries
      plan={plan}
      selectedRouteId={selectedRouteId}
      onSelectRoute={() => undefined}
    />,
  );
}

function count(html: string, text: string): number {
  return html.split(text).length - 1;
}

describe('RouteSummaries', () => {
  it('gives the reason for the recommendation', () => {
    expect(render(threeRoutePlan(), 'route-a')).toContain(
      'Severe miles are tied; Route A has the fewest High miles.',
    );
  });

  it('shows the notes when there are any', () => {
    const plan = { ...threeRoutePlan(), notes: ['Only 2 routes were found.'] };

    expect(render(plan, 'route-a')).toContain('<li>Only 2 routes were found.</li>');
  });

  it('lists the routes in ranked order, with the left-out route last', () => {
    const html = render(threeRoutePlan(), 'route-a');

    const positions = ['Route A', 'Route B', 'Route C'].map((label) =>
      html.indexOf(`>${label}</h3>`),
    );
    expect(positions.every((position) => position >= 0)).toBe(true);
    expect(positions).toEqual([...positions].sort((a, b) => a - b));
    expect(html).toContain('>Recommended</p>');
    expect(html).toContain('>Ranked 2 of 2</p>');
    expect(html).toContain('>Not ranked: it has a No Travel checkpoint</p>');
  });

  it('gives each route its distance, time, arrival and average risk', () => {
    const html = render(threeRoutePlan(), 'route-a');

    expect(html).toContain('<dd>52.9 mi</dd>');
    expect(html).toContain('<dd>1 h 00 min</dd>');
    expect(html).toContain('<dd>1 h 15 min</dd>');
    expect(html).toContain('<dd>Sun, Dec 13, 07:00 CST</dd>');
    expect(html).toContain('<dd>1.00 (1 Low to 4 Severe)</dd>');
    expect(count(html, '<caption>Miles at each risk level</caption>')).toBe(3);
  });

  it('checks the selected route and lists only its checkpoints', () => {
    const html = render(threeRoutePlan(), 'route-b');

    expect(count(html, 'type="radio"')).toBe(3);
    expect(count(html, 'checked=""')).toBe(1);
    expect(count(html, '<details')).toBe(1);
    expect(html).toContain('<summary>Checkpoints (4)</summary>');
    expect(html).toContain('<td>High, from wind</td>');
  });

  it('shows a route warning', () => {
    expect(render(threeRoutePlan(), 'route-a')).toContain('<li>Truck restriction: low bridge</li>');
  });
});
