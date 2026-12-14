/** Codes made in the browser. The back end's codes, such as "invalid_input", pass through. */
export const CLIENT_ERROR_CODE = {
  /** No answer: the server is down or the connection dropped. */
  network: 'network_error',
  /** No answer in time. */
  timeout: 'timeout',
  /** An answer that does not match the agreed shape. */
  badResponse: 'bad_response',
  /** An error status without the API's error JSON, such as a proxy's HTML page. */
  http: 'http_error',
} as const;

interface ApiErrorDetails {
  /** The HTTP status, or 0 when no response arrived. */
  status: number;
  code: string;
  /** Safe to show the user. */
  message: string;
  /** The input field at fault, such as "origin.lat", when the back end names one. */
  field?: string | null;
}

/**
 * Every failed API call ends as one of these, whatever went wrong. It mirrors the back
 * end's error JSON, {"error": {"code", "message", "field"}}, so the UI reads errors one way.
 */
export class ApiError extends Error {
  override readonly name = 'ApiError';
  readonly status: number;
  readonly code: string;
  readonly field: string | null;

  constructor({ status, code, message, field = null }: ApiErrorDetails) {
    super(message);
    this.status = status;
    this.code = code;
    this.field = field;
  }

  /** True when the request never got an answer, so trying again may work. */
  get isNetworkFailure(): boolean {
    return this.code === CLIENT_ERROR_CODE.network;
  }
}
