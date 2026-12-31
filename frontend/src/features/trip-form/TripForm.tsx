import { zodResolver } from '@hookform/resolvers/zod';
import Alert from '@mui/material/Alert';
import Button from '@mui/material/Button';
import InputAdornment from '@mui/material/InputAdornment';
import Stack from '@mui/material/Stack';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import { useState } from 'react';
import { Controller, useForm, useWatch } from 'react-hook-form';
import { ApiError } from '../../api/client';
import { usePlanTrip } from '../../api/queries';
import type { Interval, Place } from '../../api/types';
import { toLocalInput } from '../../lib/format';
import { IntervalToggle } from './IntervalToggle';
import { PlaceAutocomplete } from './PlaceAutocomplete';
import {
  MAX_DAYS_AHEAD,
  nextHour,
  parseLoad,
  PERMIT_LOAD_LB,
  toTripInput,
  tripSchema,
  type TripFormDraft,
  type TripFormValues,
} from './schema';

const DAY_MS = 24 * 60 * 60 * 1000;
/** API field names and the form fields that show their errors. */
const FIELD_NAMES: Record<string, keyof TripFormValues> = {
  origin: 'origin',
  destination: 'destination',
  departure_local: 'departure',
  load_weight_lb: 'load',
};

interface TripFormProps {
  initial: TripFormDraft;
  interval: Interval;
  onIntervalChange: (interval: Interval) => void;
  onPlanned: (tripId: string, submitted: TripFormDraft) => void;
}

export function TripForm({
  initial,
  interval,
  onIntervalChange,
  onPlanned,
}: TripFormProps) {
  const planTrip = usePlanTrip();
  const [openedAt] = useState(Date.now);
  const { control, handleSubmit, setValue, setError, getFieldState } = useForm<
    TripFormDraft,
    unknown,
    TripFormValues
  >({
    defaultValues: initial,
    resolver: zodResolver(tripSchema) as never,
  });
  const [origin, load] = useWatch({ control, name: ['origin', 'load'] });
  const timeZone = origin?.timezone ?? Intl.DateTimeFormat().resolvedOptions().timeZone;

  const chooseOrigin = (place: Place | null) => {
    setValue('origin', place, { shouldValidate: place !== null, shouldDirty: true });
    // Times are read at the origin, so the suggested hour has to follow it.
    if (place && !getFieldState('departure').isDirty) {
      setValue('departure', nextHour(place.timezone));
    }
  };

  const submit = handleSubmit((values) => {
    planTrip.mutate(toTripInput(values), {
      onSuccess: ({ id }) => onPlanned(id, values),
      onError: (error) => {
        if (!(error instanceof ApiError)) return;
        for (const [path, message] of Object.entries(error.fields)) {
          const field = FIELD_NAMES[path.split('.')[0] ?? ''];
          if (field) setError(field, { message }, { shouldFocus: true });
        }
      },
    });
  });
  const hasFieldErrors =
    planTrip.error instanceof ApiError && Object.keys(planTrip.error.fields).length > 0;

  return (
    <Stack component="form" noValidate onSubmit={submit} spacing={2.25}>
      <Typography component="h2" variant="h2">
        Plan your trip
      </Typography>
      <Controller
        name="origin"
        control={control}
        render={({ field, fieldState }) => (
          <PlaceAutocomplete
            label="Origin"
            value={field.value}
            onChange={chooseOrigin}
            onBlur={field.onBlur}
            inputRef={field.ref}
            error={fieldState.error?.message}
          />
        )}
      />
      <Controller
        name="destination"
        control={control}
        render={({ field, fieldState }) => (
          <PlaceAutocomplete
            label="Destination"
            value={field.value}
            onChange={field.onChange}
            onBlur={field.onBlur}
            inputRef={field.ref}
            error={fieldState.error?.message}
          />
        )}
      />
      <Controller
        name="departure"
        control={control}
        render={({ field: { ref, ...field }, fieldState }) => (
          <TextField
            {...field}
            inputRef={ref}
            type="datetime-local"
            label="Departure"
            error={Boolean(fieldState.error)}
            helperText={
              fieldState.error?.message ??
              (origin
                ? `Local time in ${origin.label.split(',')[0]}, up to ${MAX_DAYS_AHEAD} days ahead`
                : 'Local time at the origin')
            }
            slotProps={{
              inputLabel: { shrink: true },
              htmlInput: {
                min: toLocalInput(new Date(openedAt), timeZone),
                max: toLocalInput(new Date(openedAt + MAX_DAYS_AHEAD * DAY_MS), timeZone),
              },
            }}
          />
        )}
      />
      <Controller
        name="load"
        control={control}
        render={({ field: { ref, ...field }, fieldState }) => (
          <TextField
            {...field}
            inputRef={ref}
            label="Load weight"
            placeholder="42,000"
            error={Boolean(fieldState.error)}
            helperText={
              fieldState.error?.message ??
              (parseLoad(load) > PERMIT_LOAD_LB
                ? 'Loads this heavy usually need an overweight permit'
                : 'Cargo only, without the truck')
            }
            slotProps={{
              htmlInput: { inputMode: 'numeric', autoComplete: 'off' },
              input: {
                endAdornment: <InputAdornment position="end">lb</InputAdornment>,
              },
            }}
          />
        )}
      />
      <IntervalToggle value={interval} onChange={onIntervalChange} />
      {planTrip.isError && !hasFieldErrors && (
        <Alert severity="error">{planTrip.error.message}</Alert>
      )}
      <Button
        type="submit"
        variant="contained"
        size="large"
        loading={planTrip.isPending}
        loadingPosition="start"
      >
        {planTrip.isPending ? 'Finding truck routes…' : 'Compare routes'}
      </Button>
    </Stack>
  );
}
