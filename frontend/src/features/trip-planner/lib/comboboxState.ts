/**
 * The list state of an address field, as a pure reducer so it is tested without a
 * browser. It follows the WAI-ARIA combobox pattern: focus stays in the text box, and
 * the arrow keys move a highlight through the list (the "active" option).
 */

export interface ComboboxState {
  isOpen: boolean;
  /** The highlighted option, or -1 for none. */
  activeIndex: number;
}

export type ComboboxAction =
  { type: 'typed' } | { type: 'moved'; step: 1 | -1; optionCount: number } | { type: 'closed' };

export const CLOSED_COMBOBOX: ComboboxState = { isOpen: false, activeIndex: -1 };

const NO_OPTION = -1;

export function comboboxReducer(state: ComboboxState, action: ComboboxAction): ComboboxState {
  switch (action.type) {
    case 'typed':
      // New text means new suggestions: open the list, highlight nothing yet.
      return { isOpen: true, activeIndex: NO_OPTION };
    case 'moved':
      return { isOpen: true, activeIndex: nextIndex(state, action.step, action.optionCount) };
    case 'closed':
      return CLOSED_COMBOBOX;
  }
}

/** Down from nothing goes to the first option, up to the last; both wrap around. */
function nextIndex(state: ComboboxState, step: 1 | -1, optionCount: number): number {
  if (optionCount === 0) {
    return NO_OPTION;
  }
  if (!state.isOpen || state.activeIndex === NO_OPTION || state.activeIndex >= optionCount) {
    return step === 1 ? 0 : optionCount - 1;
  }
  return (state.activeIndex + step + optionCount) % optionCount;
}
