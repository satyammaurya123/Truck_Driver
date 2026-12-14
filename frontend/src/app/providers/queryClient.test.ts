import { describe, expect, it } from 'vitest';

import { ApiError, CLIENT_ERROR_CODE } from '@/shared/api';

import { shouldRetry } from './queryClient';

function apiError(status: number, code: string): ApiError {
  return new ApiError({ status, code, message: 'failed' });
}

describe('shouldRetry', () => {
  it('retries a network failure once', () => {
    const noAnswer = apiError(0, CLIENT_ERROR_CODE.network);

    expect(shouldRetry(0, noAnswer)).toBe(true);
    expect(shouldRetry(1, noAnswer)).toBe(false);
  });

  it.each([
    ['a bad input', apiError(400, 'invalid_input')],
    ['a provider failure, already retried by the back end', apiError(503, 'provider_rate_limited')],
    ['a timeout', apiError(0, CLIENT_ERROR_CODE.timeout)],
    ['an unexpected answer', apiError(200, CLIENT_ERROR_CODE.badResponse)],
    ['a bug in our code', new TypeError('x is undefined')],
  ])('does not retry %s', (_name, error) => {
    expect(shouldRetry(0, error)).toBe(false);
  });
});
