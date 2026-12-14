/** How long one health check may take. An awake server answers in well under a second. */
export const HEALTH_TIMEOUT_MS = 5_000;

/** The pause between health checks while the server starts. */
export const HEALTH_RETRY_DELAY_MS = 2_000;

/**
 * When the page stops asking. Render's free server takes about a minute to wake; three
 * minutes leaves room for a slow start.
 */
export const WAKE_GIVE_UP_MS = 180_000;
