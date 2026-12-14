import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';

import { ServerStatusMessage } from './ServerStatusMessage';

describe('ServerStatusMessage', () => {
  it('keeps an empty live region while all is well', () => {
    expect(renderToStaticMarkup(<ServerStatusMessage state="ready" />)).toBe(
      '<p role="status"></p>',
    );
  });

  it('says why the app waits while the server wakes', () => {
    expect(renderToStaticMarkup(<ServerStatusMessage state="waking" />)).toContain(
      '<p role="status">Connecting to the server.',
    );
  });
});
