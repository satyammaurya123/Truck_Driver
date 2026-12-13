import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import * as z from 'zod/mini';

import { ApiClient, type FetchFunction } from './ApiClient';
import { ApiError } from './ApiError';

const BASE_URL = 'http://api.test';
const greetingSchema = z.object({ greeting: z.string() });

function jsonAnswer(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

/** A fetch that answers every call with the same response, and records the calls. */
function answering(response: Response) {
  return vi.fn<FetchFunction>(() => Promise.resolve(response));
}

/** A fetch that never answers; it rejects only when its signal aborts, as the real one does. */
const neverAnswers: FetchFunction = (_url, init) =>
  new Promise((_resolve, reject) => {
    init.signal?.addEventListener('abort', () => {
      reject(new DOMException('The operation was aborted.', 'AbortError'));
    });
  });

async function failureOf(promise: Promise<unknown>): Promise<unknown> {
  try {
    await promise;
  } catch (error) {
    return error;
  }
  throw new Error('Expected the request to fail.');
}

async function apiErrorOf(promise: Promise<unknown>): Promise<ApiError> {
  const error = await failureOf(promise);
  if (!(error instanceof ApiError)) {
    throw new Error('Expected an ApiError.', { cause: error });
  }
  return error;
}

describe('ApiClient', () => {
  beforeEach(() => {
    vi.spyOn(console, 'error').mockImplementation(() => undefined);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('gets JSON from the base URL and returns the checked data', async () => {
    const fetchFunction = answering(jsonAnswer(200, { greeting: 'hello' }));
    const client = new ApiClient({ baseUrl: BASE_URL, fetchFunction });

    const data = await client.get('/api/hello', greetingSchema);

    expect(data).toEqual({ greeting: 'hello' });
    const [url, init] = fetchFunction.mock.calls[0] ?? [];
    expect(url).toBe('http://api.test/api/hello');
    expect(init?.method).toBe('GET');
    expect(init?.headers).toEqual({ Accept: 'application/json' });
  });

  it('posts the body as JSON', async () => {
    const fetchFunction = answering(jsonAnswer(200, { greeting: 'hi' }));
    const client = new ApiClient({ baseUrl: BASE_URL, fetchFunction });

    await client.post('/api/hello', { name: 'Ana' }, greetingSchema);

    const [, init] = fetchFunction.mock.calls[0] ?? [];
    expect(init?.method).toBe('POST');
    expect(init?.headers).toEqual({
      Accept: 'application/json',
      'Content-Type': 'application/json',
    });
    expect(init?.body).toBe('{"name":"Ana"}');
  });

  it("turns the back end's error JSON into an ApiError with its field", async () => {
    const body = {
      error: { code: 'invalid_input', message: 'Too heavy.', field: 'load_weight_lb' },
    };
    const client = new ApiClient({
      baseUrl: BASE_URL,
      fetchFunction: answering(jsonAnswer(400, body)),
    });

    const error = await apiErrorOf(client.get('/api/hello', greetingSchema));

    expect(error).toMatchObject({
      status: 400,
      code: 'invalid_input',
      message: 'Too heavy.',
      field: 'load_weight_lb',
    });
  });

  it('explains an error page without the error JSON, such as a proxy 502', async () => {
    const page = new Response('<html>Bad gateway</html>', { status: 502 });
    const client = new ApiClient({ baseUrl: BASE_URL, fetchFunction: answering(page) });

    const error = await apiErrorOf(client.get('/api/hello', greetingSchema));

    expect(error).toMatchObject({ status: 502, code: 'http_error', field: null });
    expect(error.message).toBe('The server is unavailable right now. Please try again.');
  });

  it('refuses an answer with an unexpected shape', async () => {
    const client = new ApiClient({
      baseUrl: BASE_URL,
      fetchFunction: answering(jsonAnswer(200, { greeting: 42 })),
    });

    const error = await apiErrorOf(client.get('/api/hello', greetingSchema));

    expect(error).toMatchObject({ status: 200, code: 'bad_response' });
    expect(console.error).toHaveBeenCalledOnce();
  });

  it('reports a network failure, which may be retried', async () => {
    const client = new ApiClient({
      baseUrl: BASE_URL,
      fetchFunction: () => Promise.reject(new TypeError('Failed to fetch')),
    });

    const error = await apiErrorOf(client.get('/api/hello', greetingSchema));

    expect(error).toMatchObject({ status: 0, code: 'network_error' });
    expect(error.isNetworkFailure).toBe(true);
  });

  it('gives up after the time limit', async () => {
    const client = new ApiClient({ baseUrl: BASE_URL, fetchFunction: neverAnswers });

    const error = await apiErrorOf(client.get('/api/hello', greetingSchema, { timeoutMs: 5 }));

    expect(error).toMatchObject({ status: 0, code: 'timeout' });
    expect(error.isNetworkFailure).toBe(false);
  });

  it("hands back the caller's cancellation as it is, not as an ApiError", async () => {
    const client = new ApiClient({ baseUrl: BASE_URL, fetchFunction: neverAnswers });
    const caller = new AbortController();

    const request = client.get('/api/hello', greetingSchema, { signal: caller.signal });
    caller.abort();
    const error = await failureOf(request);

    expect(error).not.toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ name: 'AbortError' });
  });
});
