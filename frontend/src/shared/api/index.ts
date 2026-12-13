import { ApiClient } from './ApiClient';
import { API_BASE_URL } from './config';

export { ApiError, CLIENT_ERROR_CODE } from './ApiError';
export type { RequestOptions } from './ApiClient';

/** The one client the app uses to call our back end. */
export const apiClient = new ApiClient({ baseUrl: API_BASE_URL });
