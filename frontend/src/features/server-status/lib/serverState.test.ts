import { describe, expect, it } from 'vitest';

import { WAKE_GIVE_UP_MS } from '../config';
import { serverState, serverStatusText, shouldKeepWaking } from './serverState';

describe('serverState', () => {
  it('is checking until the first check fails or answers', () => {
    expect(serverState({ status: 'pending', failureCount: 0 })).toBe('checking');
  });

  it('is waking while checks fail and the page keeps asking', () => {
    expect(serverState({ status: 'pending', failureCount: 1 })).toBe('waking');
    expect(serverState({ status: 'pending', failureCount: 12 })).toBe('waking');
  });

  it('is ready once the server answers, and unreachable once the page gives up', () => {
    expect(serverState({ status: 'success', failureCount: 3 })).toBe('ready');
    expect(serverState({ status: 'error', failureCount: 40 })).toBe('unreachable');
  });
});

describe('shouldKeepWaking', () => {
  const firstCheckAt = 1_000_000;

  it('keeps asking until the give-up time after the first check', () => {
    expect(shouldKeepWaking(firstCheckAt, firstCheckAt + 5_000)).toBe(true);
    expect(shouldKeepWaking(firstCheckAt, firstCheckAt + WAKE_GIVE_UP_MS - 1)).toBe(true);
  });

  it('stops at the give-up time', () => {
    expect(shouldKeepWaking(firstCheckAt, firstCheckAt + WAKE_GIVE_UP_MS)).toBe(false);
  });

  it('keeps asking when no check has started yet', () => {
    expect(shouldKeepWaking(null, firstCheckAt)).toBe(true);
  });
});

describe('serverStatusText', () => {
  it('says nothing while all is well, so nothing flashes on a quick answer', () => {
    expect(serverStatusText('checking')).toBe('');
    expect(serverStatusText('ready')).toBe('');
  });

  it('explains the wait while the server wakes, and what to do when it never answers', () => {
    expect(serverStatusText('waking')).toContain('about a minute');
    expect(serverStatusText('unreachable')).toContain('Reload the page');
  });
});
