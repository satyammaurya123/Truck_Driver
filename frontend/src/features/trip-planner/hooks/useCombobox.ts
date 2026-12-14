import { useReducer, type KeyboardEvent } from 'react';

import { CLOSED_COMBOBOX, comboboxReducer } from '../lib/comboboxState';

interface UseComboboxOptions<Option> {
  options: readonly Option[];
  onTextChange: (text: string) => void;
  onChoose: (option: Option) => void;
}

/** Keyboard and list behavior for an editable combobox (WAI-ARIA list autocomplete). */
export function useCombobox<Option>({
  options,
  onTextChange,
  onChoose,
}: UseComboboxOptions<Option>) {
  const [state, dispatch] = useReducer(comboboxReducer, CLOSED_COMBOBOX);
  const isExpanded = state.isOpen && options.length > 0;
  const activeIndex = isExpanded && state.activeIndex < options.length ? state.activeIndex : -1;

  function choose(option: Option): void {
    dispatch({ type: 'closed' });
    onChoose(option);
  }

  function handleTextChange(text: string): void {
    dispatch({ type: 'typed' });
    onTextChange(text);
  }

  function handleKeyDown(event: KeyboardEvent<HTMLInputElement>): void {
    switch (event.key) {
      case 'ArrowDown':
      case 'ArrowUp':
        event.preventDefault(); // keeps the text cursor where it is
        dispatch({
          type: 'moved',
          step: event.key === 'ArrowDown' ? 1 : -1,
          optionCount: options.length,
        });
        break;
      case 'Enter': {
        const option = options[activeIndex];
        // With an option highlighted, Enter chooses it. Otherwise it submits the form.
        if (option !== undefined) {
          event.preventDefault();
          choose(option);
        }
        break;
      }
      case 'Escape':
        if (state.isOpen) {
          event.preventDefault();
          dispatch({ type: 'closed' });
        }
        break;
    }
  }

  function handleBlur(): void {
    dispatch({ type: 'closed' });
  }

  return { isExpanded, activeIndex, choose, handleTextChange, handleKeyDown, handleBlur };
}
