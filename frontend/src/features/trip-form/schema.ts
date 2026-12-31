import { z } from 'zod';
import type { Place, Trip, TripInput } from '../../api/types';
import { toLocalInput } from '../../lib/format';

export const MAX_LOAD_LB = 100_000;
/** Above this, a typical loaded truck passes the 80,000 lb federal gross limit. */
export const PERMIT_LOAD_LB = 45_000;
export const MAX_DAYS_AHEAD = 10;
const HOUR_MS = 60 * 60 * 1000;

const place = (message: string) =>
  z.custom<Place>((value) => value !== null && value !== undefined, { message });

export const tripSchema = z
  .object({
    origin: place('Choose an origin from the list.'),
    destination: place('Choose a destination from the list.'),
    departure: z.string().min(1, 'Enter a date and time.'),
    load: z
      .string()
      .trim()
      .regex(/^(\d+|\d{1,3}(,\d{3})+)$/, 'Enter the load weight in pounds.')
      .refine(
        (value) => parseLoad(value) <= MAX_LOAD_LB,
        `Enter ${MAX_LOAD_LB.toLocaleString('en-US')} lb or less.`,
      ),
  })
  .refine((values) => values.origin.label !== values.destination.label, {
    path: ['destination'],
    message: 'Choose a different destination.',
  });

export type TripFormValues = z.infer<typeof tripSchema>;
export type TripFormDraft = Omit<TripFormValues, 'origin' | 'destination'> & {
  origin: Place | null;
  destination: Place | null;
};

export function parseLoad(value: string): number {
  return Number(value.replaceAll(',', ''));
}

/** The next full hour, as the clock at that place shows it. */
export function nextHour(timeZone: string, now = Date.now()): string {
  return toLocalInput(new Date(Math.ceil((now + 60_000) / HOUR_MS) * HOUR_MS), timeZone);
}

export function toTripInput(values: TripFormValues): TripInput {
  const stop = ({ label, latitude, longitude }: Place) => ({
    label,
    latitude,
    longitude,
  });
  return {
    origin: stop(values.origin),
    destination: stop(values.destination),
    departure_local: values.departure.slice(0, 16),
    load_weight_lb: parseLoad(values.load),
  };
}

export function emptyDraft(): TripFormDraft {
  const timeZone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  return { origin: null, destination: null, departure: nextHour(timeZone), load: '' };
}

/** Reopen a planned trip for editing. A departure that has passed moves to the next hour. */
export function draftFromTrip(trip: Trip): TripFormDraft {
  const { timezone } = trip.origin;
  const passed = new Date(trip.departure_at).getTime() < Date.now();
  return {
    origin: trip.origin,
    destination: trip.destination,
    departure: passed
      ? nextHour(timezone)
      : toLocalInput(new Date(trip.departure_at), timezone),
    load: trip.load_weight_lb.toLocaleString('en-US'),
  };
}
