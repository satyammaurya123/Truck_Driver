type HourListener = () => void;

/**
 * The heatmap slider's hour, 0 to 48 after departure, kept outside React state.
 *
 * Dragging the slider changes the hour many times a second. Held in React state by the
 * screen, every change would render the whole screen again: the form, the route summaries
 * and the map. Held here, only the slider (through `useSyncExternalStore`) and the map
 * (through `subscribe`) hear about it.
 *
 * `get` and `subscribe` are the pair `useSyncExternalStore` expects, as in `MapController`.
 */
export class HeatmapHour {
  private hour = 0;
  private readonly listeners = new Set<HourListener>();

  readonly get = (): number => this.hour;

  /** Moves to the hour and tells every listener. The same hour again tells no one. */
  readonly set = (hour: number): void => {
    if (hour === this.hour) {
      return;
    }
    this.hour = hour;
    for (const listener of this.listeners) {
      listener();
    }
  };

  /** Calls the listener on every change. Returns a function that stops it. */
  readonly subscribe = (listener: HourListener): (() => void) => {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  };
}
