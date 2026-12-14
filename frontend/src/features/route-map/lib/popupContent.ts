import type { DetailRow } from '@/features/trip-planner';

/**
 * The popup's content as DOM nodes. Text goes in through `textContent`, never as HTML,
 * so nothing in the data can become markup.
 */
export function popupContent(title: string, rows: readonly DetailRow[]): HTMLElement {
  const root = document.createElement('div');

  const heading = document.createElement('strong');
  heading.textContent = title;
  root.append(heading);

  const list = document.createElement('dl');
  for (const row of rows) {
    const term = document.createElement('dt');
    term.textContent = row.label;
    const value = document.createElement('dd');
    value.textContent = row.value;
    list.append(term, value);
  }
  root.append(list);

  return root;
}
