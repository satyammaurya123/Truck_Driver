import { describe, expect, it, vi } from 'vitest';

import { HeatmapHour } from './HeatmapHour';

describe('HeatmapHour', () => {
  it('starts at hour 0, the departure', () => {
    expect(new HeatmapHour().get()).toBe(0);
  });

  it('moves to a new hour and tells every listener', () => {
    const hour = new HeatmapHour();
    const slider = vi.fn();
    const map = vi.fn();
    hour.subscribe(slider);
    hour.subscribe(map);

    hour.set(5);

    expect(hour.get()).toBe(5);
    expect(slider).toHaveBeenCalledTimes(1);
    expect(map).toHaveBeenCalledTimes(1);
  });

  it('tells no one when the hour does not change', () => {
    const hour = new HeatmapHour();
    const listener = vi.fn();
    hour.subscribe(listener);

    hour.set(0);

    expect(listener).not.toHaveBeenCalled();
  });

  it('stops telling a listener once it unsubscribes', () => {
    const hour = new HeatmapHour();
    const listener = vi.fn();
    const unsubscribe = hour.subscribe(listener);

    hour.set(1);
    unsubscribe();
    hour.set(2);

    expect(listener).toHaveBeenCalledTimes(1);
  });
});
