import { expect, test } from 'vitest';
import type { Place, Trip } from '../../api/types';
import { draftFromTrip, nextHour, toTripInput, tripSchema } from './schema';

const chicago: Place = {
  label: 'Chicago, IL',
  latitude: 41.9,
  longitude: -87.6,
  timezone: 'America/Chicago',
};
const denver: Place = {
  label: 'Denver, CO',
  latitude: 39.7,
  longitude: -105,
  timezone: 'America/Denver',
};
const valid = {
  origin: chicago,
  destination: denver,
  departure: '2026-12-31T08:00',
  load: '42,000',
};

function errorFor(changes: object) {
  const result = tripSchema.safeParse({ ...valid, ...changes });
  return result.success ? null : result.error.issues[0]?.path[0];
}

test('accepts a complete form', () => {
  expect(errorFor({})).toBeNull();
  expect(errorFor({ load: '0' })).toBeNull();
});

test.each([
  [{ origin: null }, 'origin'],
  [{ destination: null }, 'destination'],
  [{ destination: chicago }, 'destination'],
  [{ departure: '' }, 'departure'],
  [{ load: '' }, 'load'],
  [{ load: '-5' }, 'load'],
  [{ load: '4,2' }, 'load'],
  [{ load: '42000.5' }, 'load'],
  [{ load: '100,001' }, 'load'],
])('rejects %o', (changes, field) => {
  expect(errorFor(changes)).toBe(field);
});

test('sends the load as a number and the departure as origin time', () => {
  expect(toTripInput(valid)).toMatchObject({
    departure_local: '2026-12-31T08:00',
    load_weight_lb: 42000,
  });
});

test('suggests the next full hour on the clock at the origin', () => {
  const now = Date.UTC(2026, 11, 31, 20, 10);
  expect(nextHour('America/Chicago', now)).toBe('2026-12-31T15:00');
  expect(nextHour('America/Denver', now)).toBe('2026-12-31T14:00');
});

test('editing a trip whose departure has passed moves it to the future', () => {
  const trip: Trip = {
    id: 'x',
    origin: chicago,
    destination: denver,
    departure_at: '2020-01-01T00:00:00Z',
    load_weight_lb: 42000,
  };
  const draft = draftFromTrip(trip);
  expect(draft.load).toBe('42,000');
  expect(draft.departure > '2026').toBe(true);
});
