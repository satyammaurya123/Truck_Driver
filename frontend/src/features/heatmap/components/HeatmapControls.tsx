import { useId } from 'react';

import type { Heatmap } from '@/features/trip-planner';

import { useHourValue } from '../hooks/useHeatmapHour';
import type { HeatmapHour } from '../lib/HeatmapHour';
import { formatHourLabel } from '../lib/hourLabel';
import styles from './HeatmapControls.module.css';

interface HeatmapControlsProps {
  heatmap: Heatmap;
  /** The plan's time zone, the origin's: every time in the plan is shown in it. */
  timeZone: string;
  hour: HeatmapHour;
  visible: boolean;
  onVisibleChange: (visible: boolean) => void;
}

/**
 * Shows or hides the weather heatmap, and picks its hour with a slider: from the
 * departure (hour 0) to 48 hours later.
 *
 * Moving the slider renders only this component again, for the new time. The map does
 * not wait for React: it listens to `hour` itself.
 */
export function HeatmapControls({
  heatmap,
  timeZone,
  hour,
  visible,
  onVisibleChange,
}: HeatmapControlsProps) {
  const headingId = useId();
  const sliderId = useId();
  const hourValue = useHourValue(hour);
  const timeText = formatHourLabel(heatmap.start_utc, hourValue, timeZone);

  return (
    <section className={styles.controls} aria-labelledby={headingId}>
      <h2 id={headingId} className={styles.heading}>
        Weather heatmap
      </h2>
      <label className={styles.toggle}>
        <input
          type="checkbox"
          checked={visible}
          onChange={(event) => {
            onVisibleChange(event.target.checked);
          }}
        />
        Show heatmap
      </label>
      <label htmlFor={sliderId}>Hours after departure</label>
      <input
        id={sliderId}
        className={styles.slider}
        type="range"
        min={0}
        max={heatmap.hour_count - 1}
        step={1}
        value={hourValue}
        aria-valuetext={timeText}
        disabled={!visible}
        onChange={(event) => {
          hour.set(event.target.valueAsNumber);
        }}
      />
      {/* Not a live region: the slider already tells screen readers its time. */}
      <p className={styles.time}>{timeText}</p>
    </section>
  );
}
