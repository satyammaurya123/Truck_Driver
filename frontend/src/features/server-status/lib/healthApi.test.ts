import { afterEach, describe, expect, it, vi } from 'vitest';

import { ApiError, CLIENT_ERROR_CODE } from '@/shared/api';
import { API_BASE_URL } from '@/shared/api/config';

import { checkHealth } from './healthApi';

function stubFetch(body: unknown) {
  const fetchMock = vi.fn<typeof fetch>(() =>
    Promise.resolve(new Response(JSON.stringify(body), { status: 200 })),
  );
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

describe('checkHealth', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('asks the health endpoint', async () => {
    const fetchMock = stubFetch({ status: 'ok' });

    await expect(checkHealth()).resolves.toEqual({ status: 'ok' });

    const [url, init] = fetchMock.mock.calls[0] ?? [];
    expect(url).toBe(`${API_BASE_URL}/api/health`);
    expect(init?.method).toBe('GET');
  });

  it('rejects any other answer, such as a host page shown while the server starts', async () => {
    stubFetch({ status: 'starting' });

    const error: unknown = await checkHealth().catch((caught: unknown) => caught);

    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).code).toBe(CLIENT_ERROR_CODE.badResponse);
  });
});
