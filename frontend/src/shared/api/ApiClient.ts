import * as z from 'zod/mini';

import { ApiError, CLIENT_ERROR_CODE } from './ApiError';
import { DEFAULT_TIMEOUT_MS } from './config';

/** The part of `fetch` the client uses. Tests pass a fake. */
export type FetchFunction = (url: string, init: RequestInit) => Promise<Response>;

export interface ApiClientOptions {
  baseUrl: string;
  /** Defaults to the browser's `fetch`, looked up on each call. */
  fetchFunction?: FetchFunction;
  timeoutMs?: number;
}

export interface RequestOptions {
  /** Cancels the request, as TanStack Query does when a result is no longer needed. */
  signal?: AbortSignal;
  /** Overrides the client's time limit for this request. */
  timeoutMs?: number;
}

/** The back end's error JSON: {"error": {"code", "message", "field"}}. */
const errorBodySchema = z.object({
  error: z.object({
    code: z.string(),
    message: z.string(),
    field: z.nullable(z.string()),
  }),
});

const FIRST_SERVER_ERROR_STATUS = 500;

/** One call, before the shared headers and the time limit are added. */
interface JsonRequest {
  method: 'GET' | 'POST';
  headers: Record<string, string>;
  body?: string;
}

/**
 * Calls our back end and returns data that is checked against a Zod schema.
 *
 * A failure always ends as an `ApiError` (time limit, no connection, error answer or
 * unexpected shape), so the UI handles errors in one way. The one exception is a
 * cancellation by the caller: its own abort error is handed back, as TanStack Query expects.
 */
export class ApiClient {
  private readonly baseUrl: string;
  private readonly fetchFunction: FetchFunction;
  private readonly timeoutMs: number;

  constructor({
    baseUrl,
    fetchFunction = (url, init) => fetch(url, init),
    timeoutMs = DEFAULT_TIMEOUT_MS,
  }: ApiClientOptions) {
    this.baseUrl = baseUrl;
    this.fetchFunction = fetchFunction;
    this.timeoutMs = timeoutMs;
  }

  get<T>(path: string, schema: z.ZodMiniType<T>, options?: RequestOptions): Promise<T> {
    return this.request(path, { method: 'GET', headers: {} }, schema, options);
  }

  post<T>(
    path: string,
    body: unknown,
    schema: z.ZodMiniType<T>,
    options?: RequestOptions,
  ): Promise<T> {
    const request: JsonRequest = {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    };
    return this.request(path, request, schema, options);
  }

  private async request<T>(
    path: string,
    { method, headers, body }: JsonRequest,
    schema: z.ZodMiniType<T>,
    { signal: callerSignal, timeoutMs = this.timeoutMs }: RequestOptions = {},
  ): Promise<T> {
    const deadline = startDeadline(timeoutMs, callerSignal);
    try {
      const response = await this.fetchFunction(this.baseUrl + path, {
        method,
        headers: { Accept: 'application/json', ...headers },
        body,
        signal: deadline.signal,
      });
      // Read inside the time limit too: a body can stall after the headers arrive.
      const answer = await readJson(response);
      if (!response.ok) {
        throw errorFromAnswer(response.status, answer);
      }
      return parseAnswer(path, response.status, answer, schema);
    } catch (error) {
      throw explainFailure(error, deadline.hasTimedOut(), callerSignal);
    } finally {
      deadline.release();
    }
  }
}

/**
 * A signal that aborts when the time limit passes or when the caller cancels.
 * Built by hand, not with AbortSignal.any, so it also works on browsers older than 2024.
 */
function startDeadline(timeoutMs: number, callerSignal: AbortSignal | undefined) {
  const controller = new AbortController();
  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);
  const cancel = () => {
    controller.abort(callerSignal?.reason);
  };
  if (callerSignal?.aborted) {
    cancel();
  } else {
    callerSignal?.addEventListener('abort', cancel, { once: true });
  }
  return {
    signal: controller.signal,
    hasTimedOut: () => timedOut,
    release: () => {
      clearTimeout(timer);
      callerSignal?.removeEventListener('abort', cancel);
    },
  };
}

/** The body as JSON, or undefined when it is empty or not JSON (such as a proxy's HTML page). */
async function readJson(response: Response): Promise<unknown> {
  const text = await response.text();
  if (!text) {
    return undefined;
  }
  try {
    return JSON.parse(text) as unknown;
  } catch {
    return undefined;
  }
}

function errorFromAnswer(status: number, body: unknown): ApiError {
  const parsed = errorBodySchema.safeParse(body);
  if (parsed.success) {
    return new ApiError({ status, ...parsed.data.error });
  }
  // An error page from something in between, such as the host's proxy.
  const message =
    status >= FIRST_SERVER_ERROR_STATUS
      ? 'The server is unavailable right now. Please try again.'
      : `The request failed (HTTP ${String(status)}).`;
  return new ApiError({ status, code: CLIENT_ERROR_CODE.http, message });
}

function parseAnswer<T>(path: string, status: number, body: unknown, schema: z.ZodMiniType<T>): T {
  const parsed = schema.safeParse(body);
  if (parsed.success) {
    return parsed.data;
  }
  // For the developer: which fields broke the agreed shape. The user gets a short message.
  console.error(`Unexpected answer from ${path}:\n${z.prettifyError(parsed.error)}`);
  throw new ApiError({
    status,
    code: CLIENT_ERROR_CODE.badResponse,
    message: 'The server sent an answer this app does not understand. Please try again.',
  });
}

function explainFailure(
  error: unknown,
  timedOut: boolean,
  callerSignal: AbortSignal | undefined,
): unknown {
  if (error instanceof ApiError) {
    return error;
  }
  if (timedOut) {
    return new ApiError({
      status: 0,
      code: CLIENT_ERROR_CODE.timeout,
      message: 'The server took too long to answer. Please try again.',
    });
  }
  if (callerSignal?.aborted) {
    return error;
  }
  // fetch rejects with a TypeError when no answer arrives at all.
  return new ApiError({
    status: 0,
    code: CLIENT_ERROR_CODE.network,
    message: 'Could not reach the server. Check your connection and try again.',
  });
}
