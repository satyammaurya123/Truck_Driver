/** Django's development server. Used when VITE_API_BASE_URL is not set in development. */
const DEV_API_BASE_URL = 'http://localhost:8000';

/** How long a request may take before the browser gives up. The plan call sets its own. */
export const DEFAULT_TIMEOUT_MS = 15_000;

/**
 * The back end's address without a trailing slash. A production build without one
 * cannot reach the API at all, so it fails loudly instead of guessing.
 */
export function resolveApiBaseUrl(configured: string | undefined, isDevelopment: boolean): string {
  const trimmed = configured?.trim().replace(/\/+$/, '');
  if (trimmed) {
    return trimmed;
  }
  if (isDevelopment) {
    return DEV_API_BASE_URL;
  }
  throw new Error('VITE_API_BASE_URL must be set when building for production.');
}

export const API_BASE_URL = resolveApiBaseUrl(
  import.meta.env.VITE_API_BASE_URL,
  import.meta.env.DEV,
);
