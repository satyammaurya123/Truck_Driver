import * as z from 'zod/mini';

import { apiClient } from '@/shared/api';

import { HEALTH_TIMEOUT_MS } from '../config';

const healthSchema = z.object({ status: z.literal('ok') });

export type Health = z.infer<typeof healthSchema>;

/** The back end's health check. Rejects with an `ApiError` while the server is down. */
export function checkHealth(signal?: AbortSignal): Promise<Health> {
  return apiClient.get('/api/health', healthSchema, { signal, timeoutMs: HEALTH_TIMEOUT_MS });
}
