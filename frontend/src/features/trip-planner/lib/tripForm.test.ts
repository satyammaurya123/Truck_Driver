import { describe, expect, it } from 'vitest';

import { ApiError } from '@/shared/api';

import type { Place } from '../types';
import {
  firstInvalidField,
  formErrorOf,
  initialTripForm,
  parseSampleInterval,
  validateTripForm,
  type TripFormValues,
} from './tripForm';

const CHICAGO: Place = {
  label: 'Chicago, IL, United States',
  lat: 41.8781,
  lng: -87.6298,
  time_zone: 'America/Chicago',
};
const DENVER: Place = {
  label: 'Denver, CO, United States',
  lat: 39.7392,
  lng: -104.9903,
  time_zone: 'America/Denver',
};
// 05:30 in Chicago.
const NOW = new Date('2026-12-13T11:30:00Z');

function filledForm(changes: Partial<TripFormValues> = {}): TripFormValues {
  return {
    origin: { text: CHICAGO.label, place: CHICAGO },
    destination: { text: DENVER.label, place: DENVER },
    departure_local: '2026-12-13T06:00',
    load_weight_lb: '34000',
    sample_interval_miles: 25,
    ...changes,
  };
}

function errorsOf(values: TripFormValues): Record<string, string | undefined> {
  const result = validateTripForm(values, NOW);
  return result.ok ? {} : result.errors;
}

describe('validateTripForm', () => {
  it('builds the request the plan endpoint takes', () => {
    const result = validateTripForm(filledForm(), NOW);

    expect(result).toEqual({
      ok: true,
      request: {
        origin: { label: CHICAGO.label, lat: 41.8781, lng: -87.6298 },
        destination: { label: DENVER.label, lat: 39.7392, lng: -104.9903 },
        departure_local: '2026-12-13T06:00',
        load_weight_lb: 34_000,
        sample_interval_miles: 25,
      },
    });
  });

  it('names every empty field of a new form', () => {
    expect(errorsOf(initialTripForm(NOW))).toEqual({
      origin: 'Enter the origin.',
      destination: 'Enter the destination.',
      load_weight_lb: 'Enter the load weight.',
    });
  });

  it('asks for a place from the list when text was typed but none chosen', () => {
    const errors = errorsOf(filledForm({ origin: { text: 'Chicag', place: null } }));

    expect(errors.origin).toBe('Choose a place from the list, so the route has an exact point.');
  });

  it('refuses the same place twice', () => {
    const errors = errorsOf(filledForm({ destination: { text: CHICAGO.label, place: CHICAGO } }));

    expect(errors.destination).toBe('Choose a destination different from the origin.');
  });

  it.each([
    ['', 'Enter the departure date and time.'],
    ['2026-12-13 06:00', 'Use the format YYYY-MM-DDTHH:MM.'],
    ['2026-12-13T05:00', 'Departure is in the past at the origin.'],
    ['2026-12-20T05:31', 'Departure must be within 7 days.'],
  ])('refuses the departure %j', (departure, message) => {
    expect(errorsOf(filledForm({ departure_local: departure })).departure_local).toBe(message);
  });

  it.each(['2026-12-13T05:15', '2026-12-20T05:30'])(
    'accepts the departure %j at the edge of the window',
    (departure) => {
      expect(validateTripForm(filledForm({ departure_local: departure }), NOW).ok).toBe(true);
    },
  );

  it("leaves the departure window to the back end when the origin's zone is unknown", () => {
    const origin = { text: CHICAGO.label, place: { ...CHICAGO, time_zone: null } };

    const result = validateTripForm(
      filledForm({ origin, departure_local: '2020-01-01T00:00' }),
      NOW,
    );

    expect(result.ok).toBe(true);
  });

  it.each([
    ['abc', 'Enter the load weight as a whole number of pounds.'],
    ['12.5', 'Enter the load weight as a whole number of pounds.'],
    ['0', 'Load weight must be 1 to 60,000 lb.'],
    ['60001', 'Load weight must be 1 to 60,000 lb.'],
  ])('refuses the load weight %j', (typed, message) => {
    expect(errorsOf(filledForm({ load_weight_lb: typed })).load_weight_lb).toBe(message);
  });

  it('accepts the heaviest load, with spaces around it', () => {
    const result = validateTripForm(filledForm({ load_weight_lb: ' 60000 ' }), NOW);

    expect(result.ok && result.request.load_weight_lb).toBe(60_000);
  });
});

describe('formErrorOf', () => {
  function apiError(field: string | null): ApiError {
    return new ApiError({ status: 400, code: 'invalid_input', message: 'Bad value.', field });
  }

  it('puts a back-end error on the field it names, even a nested one', () => {
    expect(formErrorOf(apiError('origin.lat'))).toEqual({ field: 'origin', message: 'Bad value.' });
    expect(formErrorOf(apiError('load_weight_lb'))?.field).toBe('load_weight_lb');
  });

  it('keeps an error without a known field for the whole form', () => {
    expect(formErrorOf(apiError(null))).toEqual({ field: null, message: 'Bad value.' });
    expect(formErrorOf(apiError('q'))?.field).toBeNull();
  });

  it('shows a plain message for an error that is not from the API', () => {
    expect(formErrorOf(new TypeError('x is undefined'))).toEqual({
      field: null,
      message: 'Something went wrong. Please try again.',
    });
  });

  it('has nothing to show without an error', () => {
    expect(formErrorOf(null)).toBeNull();
  });
});

describe('firstInvalidField', () => {
  it('picks the wrong field highest on the form, whatever order the errors came in', () => {
    expect(firstInvalidField({ load_weight_lb: 'x', destination: 'y' })).toBe('destination');
  });

  it('has nothing to pick when every field is fine', () => {
    expect(firstInvalidField({})).toBeNull();
    expect(firstInvalidField({ origin: undefined })).toBeNull();
  });
});

describe('parseSampleInterval', () => {
  it('accepts only the three choices', () => {
    expect(parseSampleInterval('10')).toBe(10);
    expect(parseSampleInterval('50')).toBe(50);
    expect(parseSampleInterval('30')).toBeNull();
  });
});
