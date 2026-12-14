import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';

import { RISK_LEVELS, type Heatmap } from '@/features/trip-planner';

import { HeatmapHour } from '../lib/HeatmapHour';
import { HeatmapControls } from './HeatmapControls';

const HEATMAP: Heatmap = {
  start_utc: '2026-12-14T12:00:00Z', // 06:00 in Chicago
  hour_count: 49,
  cell_size_deg: 0.5,
  levels: [...RISK_LEVELS],
  cells: [],
};

function render({ hourValue = 0, visible = true } = {}): string {
  const hour = new HeatmapHour();
  hour.set(hourValue);
  return renderToStaticMarkup(
    <HeatmapControls
      heatmap={HEATMAP}
      timeZone="America/Chicago"
      hour={hour}
      visible={visible}
      onVisibleChange={() => undefined}
    />,
  );
}

/** The one tag of this type, such as the slider's `<input type="range" ...>`. */
function inputOfType(markup: string, type: string): string {
  const tag = new RegExp(`<input[^>]*type="${type}"[^>]*>`).exec(markup)?.[0];
  if (tag === undefined) {
    throw new Error(`No ${type} input.`);
  }
  return tag;
}

describe('HeatmapControls', () => {
  it('is a native slider from hour 0 to hour 48, one hour a step', () => {
    const slider = inputOfType(render(), 'range');

    expect(slider).toContain('min="0"');
    expect(slider).toContain('max="48"');
    expect(slider).toContain('step="1"');
  });

  it('gives the hour as the time in the trip zone, plus the hours since departure', () => {
    const markup = render({ hourValue: 5 });
    const slider = inputOfType(markup, 'range');

    expect(slider).toContain('value="5"');
    expect(slider).toContain('aria-valuetext="Mon, Dec 14, 11:00 CST (+5 h)"');
    expect(markup).toMatch(/<p[^>]*>Mon, Dec 14, 11:00 CST \(\+5 h\)<\/p>/);
  });

  it('names the slider and the checkbox', () => {
    const markup = render();

    expect(markup).toMatch(/<label for="([^"]+)">Hours after departure<\/label><input id="\1"/);
    expect(markup).toContain('Show heatmap</label>');
  });

  it('checks "Show heatmap" and lets the slider move while the heatmap shows', () => {
    const markup = render({ visible: true });

    expect(inputOfType(markup, 'checkbox')).toContain('checked=""');
    expect(inputOfType(markup, 'range')).not.toContain('disabled');
  });

  it('unchecks "Show heatmap" and turns the slider off while the heatmap is hidden', () => {
    const markup = render({ visible: false });

    expect(inputOfType(markup, 'checkbox')).not.toContain('checked');
    expect(inputOfType(markup, 'range')).toContain('disabled=""');
  });
});
