import { describe, expect, it } from 'vitest';

import { CLOSED_COMBOBOX, comboboxReducer, type ComboboxState } from './comboboxState';

const OPTION_COUNT = 3;

function open(activeIndex: number): ComboboxState {
  return { isOpen: true, activeIndex };
}

function move(state: ComboboxState, step: 1 | -1, optionCount = OPTION_COUNT): ComboboxState {
  return comboboxReducer(state, { type: 'moved', step, optionCount });
}

describe('comboboxReducer', () => {
  it('opens the list with nothing highlighted when the driver types', () => {
    expect(comboboxReducer(open(2), { type: 'typed' })).toEqual(open(-1));
  });

  it('highlights the first option on Down and the last on Up', () => {
    expect(move(CLOSED_COMBOBOX, 1)).toEqual(open(0));
    expect(move(CLOSED_COMBOBOX, -1)).toEqual(open(2));
    expect(move(open(-1), 1)).toEqual(open(0));
  });

  it('moves through the options and wraps around at both ends', () => {
    expect(move(open(0), 1)).toEqual(open(1));
    expect(move(open(2), 1)).toEqual(open(0));
    expect(move(open(0), -1)).toEqual(open(2));
  });

  it('starts again when the list got shorter than the highlight', () => {
    expect(move(open(4), 1)).toEqual(open(0));
  });

  it('highlights nothing when there are no options', () => {
    expect(move(CLOSED_COMBOBOX, 1, 0)).toEqual(open(-1));
  });

  it('closes and forgets the highlight', () => {
    expect(comboboxReducer(open(1), { type: 'closed' })).toEqual(CLOSED_COMBOBOX);
  });
});
