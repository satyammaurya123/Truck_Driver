import { useId } from 'react';

import { MAX_LOAD_WEIGHT_LB, MIN_LOAD_WEIGHT_LB, SAMPLE_INTERVALS_MILES } from '../config';
import { useTripForm } from '../hooks/useTripForm';
import { formErrorOf, parseSampleInterval, type TripFormField } from '../lib/tripForm';
import type { TripRequest } from '../types';
import { PlaceField } from './PlaceField';
import styles from './TripForm.module.css';

interface TripFormProps {
  isPlanning: boolean;
  /** The last failed plan, shown next to the field the back end named. */
  planError: Error | null;
  onSubmit: (request: TripRequest) => void;
  onEdit: () => void;
}

/** The driver's input: origin, destination, departure, load weight and sample interval. */
export function TripForm({ isPlanning, planError, onSubmit, onEdit }: TripFormProps) {
  const form = useTripForm({ onSubmit, onEdit });
  const serverError = formErrorOf(planError);
  const departureId = useId();
  const loadId = useId();
  const intervalId = useId();

  /** The form's own message first; otherwise the back end's, if it names this field. */
  function errorFor(field: TripFormField): string | undefined {
    return form.errors[field] ?? (serverError?.field === field ? serverError.message : undefined);
  }

  const departureError = errorFor('departure_local');
  const loadError = errorFor('load_weight_lb');
  const intervalError = errorFor('sample_interval_miles');

  return (
    <form className={styles.form} aria-label="Plan a trip" noValidate onSubmit={form.submit}>
      <PlaceField
        label="Origin"
        name="origin"
        value={form.values.origin}
        error={errorFor('origin')}
        onTextChange={(text) => {
          form.setPlaceText('origin', text);
        }}
        onChoose={(place) => {
          form.choosePlace('origin', place);
        }}
      />
      <PlaceField
        label="Destination"
        name="destination"
        value={form.values.destination}
        error={errorFor('destination')}
        onTextChange={(text) => {
          form.setPlaceText('destination', text);
        }}
        onChoose={(place) => {
          form.choosePlace('destination', place);
        }}
      />

      <div className={styles.field}>
        <label htmlFor={departureId}>Departure</label>
        <input
          id={departureId}
          name="departure_local"
          type="datetime-local"
          value={form.values.departure_local}
          min={form.departureLimits.earliest}
          max={form.departureLimits.latest}
          aria-invalid={departureError !== undefined}
          aria-describedby={`${departureId}-hint ${departureId}-error`}
          onChange={(event) => {
            form.setDeparture(event.target.value);
          }}
        />
        <p id={`${departureId}-hint`} className={styles.hint}>
          {form.originTimeZone === null
            ? 'Local time at the origin.'
            : `Local time at the origin (${form.originTimeZone}).`}
        </p>
        <p id={`${departureId}-error`} className={styles.error}>
          {departureError}
        </p>
      </div>

      <div className={styles.field}>
        <label htmlFor={loadId}>Load weight (lb)</label>
        <input
          id={loadId}
          name="load_weight_lb"
          type="number"
          inputMode="numeric"
          min={MIN_LOAD_WEIGHT_LB}
          max={MAX_LOAD_WEIGHT_LB}
          step={1}
          value={form.values.load_weight_lb}
          aria-invalid={loadError !== undefined}
          aria-describedby={`${loadId}-error`}
          onChange={(event) => {
            form.setLoadWeight(event.target.value);
          }}
        />
        <p id={`${loadId}-error`} className={styles.error}>
          {loadError}
        </p>
      </div>

      <div className={styles.field}>
        <label htmlFor={intervalId}>Check the weather every</label>
        <select
          id={intervalId}
          name="sample_interval_miles"
          value={form.values.sample_interval_miles}
          aria-invalid={intervalError !== undefined}
          aria-describedby={`${intervalId}-error`}
          onChange={(event) => {
            const miles = parseSampleInterval(event.target.value);
            if (miles !== null) {
              form.setSampleInterval(miles);
            }
          }}
        >
          {SAMPLE_INTERVALS_MILES.map((miles) => (
            <option key={miles} value={miles}>
              {miles} miles
            </option>
          ))}
        </select>
        <p id={`${intervalId}-error`} className={styles.error}>
          {intervalError}
        </p>
      </div>

      {serverError !== null && serverError.field === null && (
        <p role="alert" className={styles.error}>
          {serverError.message}
        </p>
      )}

      <button type="submit" disabled={isPlanning}>
        {isPlanning ? 'Planning…' : 'Plan trip'}
      </button>
    </form>
  );
}
