import { useId } from 'react';

import { MAX_SEARCH_CHARS } from '../config';
import { useCombobox } from '../hooks/useCombobox';
import { usePlaceSearch } from '../hooks/usePlaceSearch';
import type { PlaceInput } from '../lib/tripForm';
import type { Place } from '../types';
import styles from './TripForm.module.css';

interface PlaceFieldProps {
  label: string;
  /** The form field it fills, such as "origin": lets the form find and focus it. */
  name: string;
  value: PlaceInput;
  error: string | undefined;
  onTextChange: (text: string) => void;
  onChoose: (place: Place) => void;
}

/**
 * An address field with suggestions (WAI-ARIA combobox). Focus stays in the text box;
 * `aria-activedescendant` tells screen readers which suggestion is highlighted.
 */
export function PlaceField({ label, name, value, error, onTextChange, onChoose }: PlaceFieldProps) {
  const inputId = useId();
  const listboxId = `${inputId}-suggestions`;
  const statusId = `${inputId}-status`;
  const errorId = `${inputId}-error`;
  const optionId = (index: number) => `${listboxId}-${String(index)}`;

  const search = usePlaceSearch(value.text, value.place);
  const combobox = useCombobox({ options: search.places, onTextChange, onChoose });

  return (
    <div className={styles.field}>
      <label htmlFor={inputId}>{label}</label>
      <input
        id={inputId}
        name={name}
        type="text"
        role="combobox"
        autoComplete="off"
        maxLength={MAX_SEARCH_CHARS}
        placeholder="City or address in the US"
        value={value.text}
        aria-autocomplete="list"
        aria-expanded={combobox.isExpanded}
        aria-controls={combobox.isExpanded ? listboxId : undefined}
        aria-activedescendant={
          combobox.activeIndex >= 0 ? optionId(combobox.activeIndex) : undefined
        }
        aria-invalid={error !== undefined}
        aria-describedby={`${statusId} ${errorId}`}
        onChange={(event) => {
          combobox.handleTextChange(event.target.value);
        }}
        onKeyDown={combobox.handleKeyDown}
        onBlur={combobox.handleBlur}
      />
      {combobox.isExpanded && (
        <ul
          id={listboxId}
          role="listbox"
          aria-label={`${label} suggestions`}
          className={styles.options}
        >
          {search.places.map((place, index) => (
            <li
              key={`${place.label}|${String(place.lat)}|${String(place.lng)}`}
              id={optionId(index)}
              role="option"
              aria-selected={index === combobox.activeIndex}
              className={index === combobox.activeIndex ? styles.activeOption : styles.option}
              // Keeps focus in the text box, so its blur does not close the list first.
              onMouseDown={(event) => {
                event.preventDefault();
              }}
              onClick={() => {
                combobox.choose(place);
              }}
            >
              {place.label}
            </li>
          ))}
        </ul>
      )}
      <p id={statusId} className={styles.hint}>
        {searchStatus(search.isSearching, search.foundNothing, search.error)}
      </p>
      <p id={errorId} className={styles.error}>
        {error}
      </p>
    </div>
  );
}

function searchStatus(isSearching: boolean, foundNothing: boolean, error: Error | null): string {
  if (error !== null) {
    return `Address search failed: ${error.message}`;
  }
  if (isSearching) {
    return 'Searching…';
  }
  if (foundNothing) {
    return 'No US place matches this text.';
  }
  return '';
}
