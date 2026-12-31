import { keepPreviousData, useMutation, useQuery } from '@tanstack/react-query';
import { ApiError, getJson, postJson } from './client';
import type {
  Analysis,
  DepartureComparison,
  Heatmap,
  Interval,
  Place,
  TripInput,
} from './types';

const FORECAST_STALE_MS = 10 * 60 * 1000;
export const MIN_PLACE_QUERY = 3;
const MAX_BUSY_RETRIES = 4;

/** Wait out short rate limits. The server keeps what it already fetched, so each try gets further. */
const waitWhenBusy = {
  retry: (count: number, error: Error) => {
    if (!(error instanceof ApiError)) return false;
    if (error.retryAfterMs !== null) return count < MAX_BUSY_RETRIES;
    return error.status === 0 && count < 1;
  },
  retryDelay: (_: number, error: Error) =>
    (error instanceof ApiError && error.retryAfterMs) || 1000,
};

/** True while a query is waiting for a busy service, before giving up. */
export function isWaitingForService(query: {
  failureReason: Error | null;
  isFetching: boolean;
}) {
  const { failureReason } = query;
  return (
    query.isFetching &&
    failureReason instanceof ApiError &&
    failureReason.retryAfterMs !== null
  );
}

export function usePlaces(query: string) {
  return useQuery({
    queryKey: ['places', query],
    queryFn: ({ signal }) =>
      getJson<Place[]>(`/places?q=${encodeURIComponent(query)}`, signal),
    enabled: query.length >= MIN_PLACE_QUERY,
    staleTime: Infinity,
    placeholderData: keepPreviousData,
  });
}

export function usePlanTrip() {
  return useMutation({
    mutationFn: (input: TripInput) => postJson<{ id: string }>('/trips', input),
  });
}

export function useAnalysis(tripId: string | undefined, interval: Interval) {
  return useQuery({
    queryKey: ['analysis', tripId, interval],
    queryFn: ({ signal }) =>
      getJson<Analysis>(`/trips/${tripId}/analysis?interval=${interval}`, signal),
    enabled: Boolean(tripId),
    staleTime: FORECAST_STALE_MS,
    // Keep the current results on screen while the interval changes, but not across trips.
    ...waitWhenBusy,
    placeholderData: (previous) => (previous?.trip.id === tripId ? previous : undefined),
  });
}

/** Compares later departures. Enable it after the analysis, which fetches the same weather. */
export function useDepartures(
  tripId: string | undefined,
  interval: Interval,
  enabled: boolean,
) {
  return useQuery({
    queryKey: ['departures', tripId, interval],
    queryFn: ({ signal }) =>
      getJson<DepartureComparison>(
        `/trips/${tripId}/departures?interval=${interval}`,
        signal,
      ),
    enabled: Boolean(tripId) && enabled,
    staleTime: FORECAST_STALE_MS,
    ...waitWhenBusy,
  });
}

export function useHeatmap(tripId: string | undefined, enabled: boolean) {
  return useQuery({
    queryKey: ['heatmap', tripId],
    queryFn: ({ signal }) => getJson<Heatmap>(`/trips/${tripId}/heatmap`, signal),
    enabled: Boolean(tripId) && enabled,
    staleTime: FORECAST_STALE_MS,
    ...waitWhenBusy,
  });
}
