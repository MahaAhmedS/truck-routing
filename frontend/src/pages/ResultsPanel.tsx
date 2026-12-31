import EditOutlined from '@mui/icons-material/EditOutlined';
import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import LinearProgress from '@mui/material/LinearProgress';
import Skeleton from '@mui/material/Skeleton';
import Stack from '@mui/material/Stack';
import Typography from '@mui/material/Typography';
import type { UseQueryResult } from '@tanstack/react-query';
import { ApiError } from '../api/client';
import { isWaitingForService } from '../api/queries';
import type { Analysis, DepartureComparison, Interval, Route, Trip } from '../api/types';
import { CheckpointList } from '../features/checkpoints/CheckpointList';
import { DepartureTimes } from '../features/departures/DepartureTimes';
import { Recommendation } from '../features/routes/Recommendation';
import { RouteCard } from '../features/routes/RouteCard';
import { IntervalToggle } from '../features/trip-form/IntervalToggle';
import { INTERVALS } from '../lib/interval';
import { formatDateTime, formatPounds, formatTime } from '../lib/format';

interface ResultsPanelProps {
  analysis: UseQueryResult<Analysis>;
  departures: UseQueryResult<DepartureComparison>;
  selectedRoute: Route | undefined;
  interval: Interval;
  onIntervalChange: (interval: Interval) => void;
  onSelectRoute: (routeId: number) => void;
  onSelectCheckpoint: (index: number) => void;
  onEdit: () => void;
  onPlanned: (tripId: string, planned: Trip) => void;
}

export function ResultsPanel({
  analysis,
  departures,
  selectedRoute,
  interval,
  onIntervalChange,
  onSelectRoute,
  onSelectCheckpoint,
  onEdit,
  onPlanned,
}: ResultsPanelProps) {
  if (analysis.isPending)
    return <LoadingResults waiting={isWaitingForService(analysis)} />;
  if (analysis.isError) {
    return (
      <FailedResults
        error={analysis.error}
        interval={interval}
        isRetrying={analysis.isFetching}
        onRetry={() => void analysis.refetch()}
        onIntervalChange={onIntervalChange}
        onEdit={onEdit}
      />
    );
  }

  const { trip, recommendation, routes, generated_at } = analysis.data;
  const ranked = recommendation.ranking.flatMap(
    (id) => routes.find((route) => route.id === id) ?? [],
  );
  return (
    <Stack spacing={2.5}>
      <TripSummary trip={trip} onEdit={onEdit} />
      <Recommendation recommendation={recommendation} />
      <DepartureTimes trip={trip} departures={departures} onPlanned={onPlanned} />
      {routes.length < 3 && (
        <Alert severity="info">
          Only{' '}
          {routes.length === 1 ? 'one distinct truck route' : 'two distinct truck routes'}{' '}
          could be found for this trip.
        </Alert>
      )}
      <Box>
        <Box sx={{ height: 4, mb: 0.5 }}>
          {analysis.isFetching && <LinearProgress aria-label="Updating the weather" />}
        </Box>
        <Stack spacing={1.25} role="group" aria-label="Routes, best first">
          {ranked.map((route) => (
            <RouteCard
              key={route.id}
              route={route}
              arrivalTimeZone={trip.destination.timezone}
              recommended={route.id === recommendation.route_id}
              selected={route.id === selectedRoute?.id}
              onSelect={() => onSelectRoute(route.id)}
            />
          ))}
        </Stack>
      </Box>
      <IntervalToggle value={interval} onChange={onIntervalChange} />
      {selectedRoute && (
        <CheckpointList route={selectedRoute} onSelect={onSelectCheckpoint} />
      )}
      <Typography variant="caption" color="text.secondary">
        Arrival times assume nonstop driving, without rest breaks. Forecast checked{' '}
        {formatTime(generated_at, trip.origin.timezone)}. Truck restriction data may be
        incomplete, so follow posted signs and official warnings.
      </Typography>
    </Stack>
  );
}

function TripSummary({ trip, onEdit }: { trip: Trip; onEdit: () => void }) {
  return (
    <Stack direction="row" sx={{ gap: 1, alignItems: 'flex-start' }}>
      <Box sx={{ flex: 1, minWidth: 0 }}>
        <Typography sx={{ fontWeight: 650 }}>
          {trip.origin.label} to {trip.destination.label}
        </Typography>
        <Typography variant="body2" color="text.secondary">
          {formatDateTime(trip.departure_at, trip.origin.timezone)} ·{' '}
          {formatPounds(trip.load_weight_lb)}
        </Typography>
      </Box>
      <Button size="small" startIcon={<EditOutlined />} onClick={onEdit}>
        Edit
      </Button>
    </Stack>
  );
}

function LoadingResults({ waiting }: { waiting: boolean }) {
  return (
    <Stack spacing={2} role="status" aria-label="Checking the weather on each route">
      <Typography color="text.secondary">Checking the weather on each route…</Typography>
      {waiting && (
        <Alert severity="info">
          The weather service is busy. This will continue by itself, usually within a
          minute.
        </Alert>
      )}
      <Skeleton variant="rounded" height={92} />
      {[1, 2, 3].map((key) => (
        <Skeleton key={key} variant="rounded" height={118} />
      ))}
    </Stack>
  );
}

interface FailedResultsProps {
  error: Error;
  interval: Interval;
  isRetrying: boolean;
  onRetry: () => void;
  onIntervalChange: (interval: Interval) => void;
  onEdit: () => void;
}

function FailedResults({
  error,
  interval,
  isRetrying,
  onRetry,
  onIntervalChange,
  onEdit,
}: FailedResultsProps) {
  const code = error instanceof ApiError ? error.code : '';
  const wider = INTERVALS.find((option) => option > interval);
  return (
    <Stack spacing={2}>
      <Alert severity="error">{error.message}</Alert>
      {code === 'interval_too_fine' && wider ? (
        <Button variant="contained" onClick={() => onIntervalChange(wider)}>
          Check every {wider} miles
        </Button>
      ) : (
        code !== 'not_found' && (
          <Button variant="contained" onClick={onRetry} loading={isRetrying}>
            Try again
          </Button>
        )
      )}
      <Button onClick={onEdit}>Plan a new trip</Button>
    </Stack>
  );
}
