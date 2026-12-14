import { describe, expect, it } from 'vitest';

import { resolveApiBaseUrl } from './config';

describe('resolveApiBaseUrl', () => {
  it('uses the configured address without a trailing slash', () => {
    expect(resolveApiBaseUrl('https://api.example.com/', false)).toBe('https://api.example.com');
  });

  it("falls back to Django's dev server in development", () => {
    expect(resolveApiBaseUrl(undefined, true)).toBe('http://localhost:8000');
    expect(resolveApiBaseUrl('  ', true)).toBe('http://localhost:8000');
  });

  it('fails a production build that has no address', () => {
    expect(() => resolveApiBaseUrl(undefined, false)).toThrow('VITE_API_BASE_URL');
  });
});
