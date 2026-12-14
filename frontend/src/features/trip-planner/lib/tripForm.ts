import { ApiError } from '@/shared/api';

import {
  DEFAULT_SAMPLE_INTERVAL_MILES,
  MAX_DEPARTURE_AHEAD_DAYS,
  MAX_LOAD_WEIGHT_LB,
  MIN_LOAD_WEIGHT_LB,
  PAST_DEPARTURE_GRACE_MINUTES,
  SAMPLE_INTERVALS_MILES,
} from '../config';
import type { Place, PlacePoint, SampleIntervalMiles, TripRequest } from '../types';
import { defaultDeparture, departureWindow, type DepartureWindow } from './localTime';

/** An address field: the text typed, and the place chosen from the list (if any). */
export interface PlaceInput {
  text: string;
  place: Place | null;
}

/**
 * What the form holds. Keys match the API's field names, so an error the back end
 * names (such as "load_weight_lb") lands on the right field.
 */
export interface TripFormValues {
  origin: PlaceInput;
  destination: PlaceInput;
  departure_local: string;
  /** As typed: the field may hold text that is not a number yet. */
  load_weight_lb: string;
  sample_interval_miles: SampleIntervalMiles;
}

export type TripFormField = keyof TripFormValues;
export type FieldErrors = Partial<Record<TripFormField, string>>;

export type TripFormResult =
  { ok: true; request: TripRequest } | { ok: false; errors: FieldErrors };

/** An error to show: next to a field, or for the whole form when `field` is null. */
export interface FormError {
  field: TripFormField | null;
  message: string;
}

const FIELDS: readonly TripFormField[] = [
  'origin',
  'destination',
  'departure_local',
  'load_weight_lb',
  'sample_interval_miles',
];

/** What <input type="datetime-local"> gives, without seconds. */
const LOCAL_TIME_PATTERN = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/;

const EMPTY_PLACE: PlaceInput = { text: '', place: null };

export function initialTripForm(now: Date): TripFormValues {
  return {
    origin: EMPTY_PLACE,
    destination: EMPTY_PLACE,
    departure_local: defaultDeparture(now),
    load_weight_lb: '',
    sample_interval_miles: DEFAULT_SAMPLE_INTERVAL_MILES,
  };
}

/** The departures the back end accepts now, as local times in the origin's zone. */
export function allowedDepartures(now: Date, timeZone?: string | null): DepartureWindow {
  return departureWindow(now, timeZone, PAST_DEPARTURE_GRACE_MINUTES, MAX_DEPARTURE_AHEAD_DAYS);
}

/** Checks the form like the back end does. Returns the request, or one message per bad field. */
export function validateTripForm(values: TripFormValues, now: Date): TripFormResult {
  const errors: FieldErrors = {};
  const origin = values.origin.place;
  const destination = values.destination.place;

  if (origin === null) {
    errors.origin = placeMessage(values.origin, 'origin');
  }
  if (destination === null) {
    errors.destination = placeMessage(values.destination, 'destination');
  } else if (origin !== null && origin.lat === destination.lat && origin.lng === destination.lng) {
    errors.destination = 'Choose a destination different from the origin.';
  }

  const departureError = checkDeparture(values.departure_local, now, origin?.time_zone);
  if (departureError !== null) {
    errors.departure_local = departureError;
  }

  const loadWeightLb = Number(values.load_weight_lb.trim());
  const loadError = checkLoadWeight(values.load_weight_lb.trim(), loadWeightLb);
  if (loadError !== null) {
    errors.load_weight_lb = loadError;
  }

  if (origin === null || destination === null || Object.keys(errors).length > 0) {
    return { ok: false, errors };
  }
  return {
    ok: true,
    request: {
      origin: toPlacePoint(origin),
      destination: toPlacePoint(destination),
      departure_local: values.departure_local,
      load_weight_lb: loadWeightLb,
      sample_interval_miles: values.sample_interval_miles,
    },
  };
}

/**
 * Where a failed plan's message belongs. The back end names fields with dots, such as
 * "origin.lat"; the first part is the form field. Anything else is for the whole form.
 */
export function formErrorOf(error: Error | null): FormError | null {
  if (error === null) {
    return null;
  }
  if (!(error instanceof ApiError)) {
    return { field: null, message: 'Something went wrong. Please try again.' };
  }
  const name = error.field?.split('.')[0];
  const field = FIELDS.find((candidate) => candidate === name) ?? null;
  return { field, message: error.message };
}

/** The first field with a message, in the order the form shows them. Null when none has one. */
export function firstInvalidField(errors: FieldErrors): TripFormField | null {
  return FIELDS.find((field) => errors[field] !== undefined) ?? null;
}

/** The select's value as a sample interval, or null if it is not one of the choices. */
export function parseSampleInterval(value: string): SampleIntervalMiles | null {
  return SAMPLE_INTERVALS_MILES.find((miles) => String(miles) === value) ?? null;
}

function placeMessage(input: PlaceInput, name: 'origin' | 'destination'): string {
  return input.text.trim() === ''
    ? `Enter the ${name}.`
    : 'Choose a place from the list, so the route has an exact point.';
}

function checkDeparture(
  departureLocal: string,
  now: Date,
  originTimeZone: string | null | undefined,
): string | null {
  if (departureLocal === '') {
    return 'Enter the departure date and time.';
  }
  if (!LOCAL_TIME_PATTERN.test(departureLocal)) {
    return 'Use the format YYYY-MM-DDTHH:MM.';
  }
  // Only with the origin's zone: in another zone the comparison would be wrong.
  if (!originTimeZone) {
    return null;
  }
  // Local times in one zone and one format compare correctly as text.
  const { earliest, latest } = allowedDepartures(now, originTimeZone);
  if (departureLocal < earliest) {
    return 'Departure is in the past at the origin.';
  }
  if (departureLocal > latest) {
    return `Departure must be within ${String(MAX_DEPARTURE_AHEAD_DAYS)} days.`;
  }
  return null;
}

function checkLoadWeight(typed: string, loadWeightLb: number): string | null {
  if (typed === '') {
    return 'Enter the load weight.';
  }
  if (!Number.isInteger(loadWeightLb)) {
    return 'Enter the load weight as a whole number of pounds.';
  }
  if (loadWeightLb < MIN_LOAD_WEIGHT_LB || loadWeightLb > MAX_LOAD_WEIGHT_LB) {
    return `Load weight must be ${formatPounds(MIN_LOAD_WEIGHT_LB)} to ${formatPounds(MAX_LOAD_WEIGHT_LB)} lb.`;
  }
  return null;
}

function formatPounds(pounds: number): string {
  return pounds.toLocaleString('en-US');
}

function toPlacePoint({ label, lat, lng }: Place): PlacePoint {
  return { label, lat, lng };
}
