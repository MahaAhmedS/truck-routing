import Autocomplete from '@mui/material/Autocomplete';
import TextField from '@mui/material/TextField';
import { useState, type Ref } from 'react';
import { MIN_PLACE_QUERY, usePlaces } from '../../api/queries';
import type { Place } from '../../api/types';
import { useDebounced } from '../../lib/useDebounced';

interface PlaceAutocompleteProps {
  label: string;
  value: Place | null;
  onChange: (place: Place | null) => void;
  onBlur: () => void;
  inputRef: Ref<HTMLInputElement>;
  error?: string;
}

export function PlaceAutocomplete({
  label,
  value,
  onChange,
  onBlur,
  inputRef,
  error,
}: PlaceAutocompleteProps) {
  const [text, setText] = useState(value?.label ?? '');
  const query = useDebounced(text.trim(), 350);
  const isSearching = query.length >= MIN_PLACE_QUERY && query !== value?.label;
  const places = usePlaces(isSearching ? query : '');

  const emptyText = places.isError
    ? places.error.message
    : text.trim().length < MIN_PLACE_QUERY
      ? 'Type at least 3 letters'
      : 'No matching places in the contiguous US';

  return (
    <Autocomplete
      value={value}
      onChange={(_, place) => onChange(place)}
      onInputChange={(_, next, reason) => {
        setText(next);
        // Editing the text means the earlier choice no longer applies.
        if (reason === 'input' && value && next !== value.label) onChange(null);
      }}
      inputValue={text}
      // Keep unmatched text, so the error below it makes sense.
      clearOnBlur={false}
      onBlur={onBlur}
      options={isSearching ? (places.data ?? []) : []}
      // The server already matched the text, including misspellings.
      filterOptions={(options) => options}
      getOptionLabel={(place) => place.label}
      getOptionKey={(place) => `${place.label}:${place.latitude}:${place.longitude}`}
      isOptionEqualToValue={(a, b) =>
        a.latitude === b.latitude && a.longitude === b.longitude
      }
      loading={places.isFetching || query !== text.trim()}
      loadingText="Searching…"
      noOptionsText={emptyText}
      autoHighlight
      renderInput={(params) => (
        <TextField
          {...params}
          label={label}
          placeholder="City, address or business"
          inputRef={inputRef}
          error={Boolean(error)}
          helperText={error}
        />
      )}
    />
  );
}
