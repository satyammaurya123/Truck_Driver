import { useState, type SubmitEvent } from 'react';
import { flushSync } from 'react-dom';

import type { DepartureWindow } from '../lib/localTime';
import { defaultDeparture } from '../lib/localTime';
import {
  allowedDepartures,
  firstInvalidField,
  initialTripForm,
  validateTripForm,
  type FieldErrors,
  type TripFormField,
  type TripFormValues,
} from '../lib/tripForm';
import type { Place, SampleIntervalMiles, TripRequest } from '../types';

type PlaceFieldName = 'origin' | 'destination';

interface UseTripFormOptions {
  onSubmit: (request: TripRequest) => void;
  /** Called on every change, so an old server error can disappear. */
  onEdit: () => void;
}

/** The trip form's values and errors, and what to do when they change or are sent. */
export function useTripForm({ onSubmit, onEdit }: UseTripFormOptions) {
  const [values, setValues] = useState<TripFormValues>(() => initialTripForm(new Date()));
  const [errors, setErrors] = useState<FieldErrors>({});
  // The picker's limits. Refreshed when the origin (and so the time zone) changes;
  // the exact check runs again on submit, with the time at that moment.
  const [departureLimits, setDepartureLimits] = useState<DepartureWindow>(() =>
    allowedDepartures(new Date()),
  );
  // Until the driver picks a time, the departure follows the origin's time zone.
  const [departureChosen, setDepartureChosen] = useState(false);

  function update<Field extends TripFormField>(field: Field, value: TripFormValues[Field]): void {
    setValues((current) => ({ ...current, [field]: value }));
    // Editing a field hides its old message; submit checks everything again.
    setErrors((current) => ({ ...current, [field]: undefined }));
    onEdit();
  }

  function setPlaceText(field: PlaceFieldName, text: string): void {
    // Typing after a choice drops the chosen place: the text no longer names it.
    update(field, { text, place: null });
  }

  function choosePlace(field: PlaceFieldName, place: Place): void {
    update(field, { text: place.label, place });
    if (field === 'origin') {
      const now = new Date();
      setDepartureLimits(allowedDepartures(now, place.time_zone));
      if (!departureChosen) {
        update('departure_local', defaultDeparture(now, place.time_zone));
      }
    }
  }

  function setDeparture(departureLocal: string): void {
    setDepartureChosen(true);
    update('departure_local', departureLocal);
  }

  function setLoadWeight(typed: string): void {
    update('load_weight_lb', typed);
  }

  function setSampleInterval(miles: SampleIntervalMiles): void {
    update('sample_interval_miles', miles);
  }

  function submit(event: SubmitEvent<HTMLFormElement>): void {
    event.preventDefault();
    const result = validateTripForm(values, new Date());
    if (!result.ok) {
      // Show the messages first, so a screen reader reads the field together with its message.
      flushSync(() => {
        setErrors(result.errors);
      });
      focusField(event.currentTarget, firstInvalidField(result.errors));
      return;
    }
    setErrors({});
    onSubmit(result.request);
  }

  return {
    values,
    errors,
    departureLimits,
    originTimeZone: values.origin.place?.time_zone ?? null,
    setPlaceText,
    choosePlace,
    setDeparture,
    setLoadWeight,
    setSampleInterval,
    submit,
  };
}

/** Moves focus to the form control named like the field (each control's `name`). */
function focusField(form: HTMLFormElement, field: TripFormField | null): void {
  if (field === null) {
    return;
  }
  const control = form.elements.namedItem(field);
  if (control instanceof HTMLElement) {
    control.focus();
  }
}
