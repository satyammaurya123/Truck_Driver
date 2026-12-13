import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';

import { ApiError } from '@/shared/api';

import { TripForm } from './TripForm';

// Rendered to HTML text in Node: enough to check structure and accessibility attributes
// without a browser. Typing and clicking are checked by hand (see WALKTHROUGH 4b).
function render(isPlanning: boolean, planError: Error | null): string {
  return renderToStaticMarkup(
    <QueryClientProvider client={new QueryClient()}>
      <TripForm
        isPlanning={isPlanning}
        planError={planError}
        onSubmit={() => undefined}
        onEdit={() => undefined}
      />
    </QueryClientProvider>,
  );
}

function count(html: string, text: string): number {
  return html.split(text).length - 1;
}

describe('TripForm', () => {
  it('has every input the brief asks for, each with a label', () => {
    const html = render(false, null);

    expect(count(html, 'role="combobox"')).toBe(2);
    expect(html).toContain('>Origin</label>');
    expect(html).toContain('>Destination</label>');
    expect(html).toContain('type="datetime-local"');
    expect(html).toContain('>Load weight (lb)</label>');
    expect(html).toContain('<option value="25" selected="">25 miles</option>');
    expect(html).toContain('>Plan trip</button>');
  });

  it('names each control after its API field, so a wrong field can get focus', () => {
    const html = render(false, null);

    for (const field of [
      'origin',
      'destination',
      'departure_local',
      'load_weight_lb',
      'sample_interval_miles',
    ]) {
      expect(html).toContain(`name="${field}"`);
    }
  });

  it('starts with closed suggestion lists', () => {
    const html = render(false, null);

    expect(count(html, 'aria-expanded="false"')).toBe(2);
    expect(html).not.toContain('role="listbox"');
  });

  it('disables the button while planning', () => {
    expect(render(true, null)).toContain('<button type="submit" disabled="">Planning…</button>');
  });

  it("shows the back end's message next to the field it names", () => {
    const error = new ApiError({
      status: 400,
      code: 'invalid_input',
      message: 'Ensure this value is less than or equal to 60000.',
      field: 'load_weight_lb',
    });

    const html = render(false, error);

    expect(html).toContain('Ensure this value is less than or equal to 60000.');
    expect(count(html, 'aria-invalid="true"')).toBe(1);
    expect(html).not.toContain('role="alert"');
  });

  it('shows a message without a field for the whole form', () => {
    const error = new ApiError({ status: 504, code: 'provider_timeout', message: 'Too slow.' });

    expect(render(false, error)).toContain('<p role="alert"');
  });
});
