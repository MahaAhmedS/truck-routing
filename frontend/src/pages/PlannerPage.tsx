import LocalShippingOutlined from '@mui/icons-material/LocalShippingOutlined';
import Skeleton from '@mui/material/Skeleton';
import Stack from '@mui/material/Stack';
import Typography from '@mui/material/Typography';
import useMediaQuery from '@mui/material/useMediaQuery';
import type { Theme } from '@mui/material/styles';
import { lazy, Suspense, useCallback, useState } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router';
import {
  isWaitingForService,
  useAnalysis,
  useDepartures,
  useHeatmap,
} from '../api/queries';
import type { HeatmapLayer, Interval } from '../api/types';
import { ForecastPanel } from '../features/heatmap/ForecastPanel';
import { createTimeline } from '../features/heatmap/timeline';
import {
  draftFromTrip,
  emptyDraft,
  type TripFormDraft,
} from '../features/trip-form/schema';
import { TripForm } from '../features/trip-form/TripForm';
import { parseInterval } from '../lib/interval';
import { AppShell } from '../layout/AppShell';
import { ColorModeButton } from '../layout/ColorModeButton';
import { ResultsPanel } from './ResultsPanel';

// MapLibre is most of the bundle, so load it after the panel is on screen.
const RouteMap = lazy(() =>
  import('../features/map/RouteMap').then((module) => ({ default: module.RouteMap })),
);
const FORECAST_PANEL_HEIGHT = 200;

/** The planning form and, once a trip exists, its results. The URL holds what is shown. */
export function PlannerPage() {
  const { tripId } = useParams();
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const isWide = useMediaQuery((theme: Theme) => theme.breakpoints.up('md'));

  const interval = parseInterval(params.get('interval'));
  const analysis = useAnalysis(tripId, interval);
  const heatmap = useHeatmap(tripId, analysis.isSuccess);
  const departures = useDepartures(
    tripId,
    interval,
    analysis.isSuccess && !analysis.isPlaceholderData,
  );

  const [draft, setDraft] = useState(emptyDraft);
  const [layer, setLayer] = useState<HeatmapLayer>('risk');
  const [timeline] = useState(createTimeline);
  const [checkpointIndex, setCheckpointIndex] = useState<number | null>(null);

  const results = tripId ? analysis.data : undefined;
  const requestedRoute = params.get('route');
  const selectedRoute =
    results?.routes.find((route) => String(route.id) === requestedRoute) ??
    results?.routes.find((route) => route.id === results.recommendation.ranking[0]);

  const changeParam = useCallback(
    (name: string, value: string) => {
      setCheckpointIndex(null);
      // Read the live URL: React Router's own value can lag behind two quick clicks.
      const next = new URLSearchParams(window.location.search);
      next.set(name, value);
      setParams(next, { replace: true });
    },
    [setParams],
  );
  const changeInterval = (next: Interval) => changeParam('interval', String(next));
  const selectRoute = useCallback(
    (routeId: number) => changeParam('route', String(routeId)),
    [changeParam],
  );

  const showTrip = (id: string, submitted: TripFormDraft) => {
    // So that Back returns to the form as it was sent.
    setDraft(submitted);
    timeline.set(0);
    setCheckpointIndex(null);
    void navigate(`/trips/${id}?interval=${interval}`);
  };
  const editTrip = () => {
    if (results) setDraft(draftFromTrip(results.trip));
    setCheckpointIndex(null);
    void navigate(`/?interval=${interval}`);
  };

  return (
    <AppShell
      mapFirst={Boolean(tripId)}
      map={
        <Suspense fallback={<Skeleton variant="rectangular" height="100%" />}>
          <RouteMap
            analysis={results}
            selectedRoute={selectedRoute}
            onSelectRoute={selectRoute}
            checkpointIndex={checkpointIndex}
            onSelectCheckpoint={setCheckpointIndex}
            heatmap={tripId ? heatmap.data : undefined}
            layer={layer}
            timeline={timeline}
            bottomInset={isWide ? FORECAST_PANEL_HEIGHT : 0}
          />
        </Suspense>
      }
      mapControls={
        results && (
          <ForecastPanel
            timeline={timeline}
            startAt={results.trip.departure_at}
            timeZone={results.trip.origin.timezone}
            layer={layer}
            onLayerChange={setLayer}
            isLoading={heatmap.isFetching}
            isWaiting={isWaitingForService(heatmap)}
            error={heatmap.error}
            onRetry={() => void heatmap.refetch()}
          />
        )
      }
      panel={
        <Stack spacing={2.5} sx={{ p: { xs: 2, md: 3 }, pt: { xs: 0.5, md: 2 } }}>
          <Stack
            component="header"
            direction="row"
            spacing={1.25}
            sx={{ alignItems: 'center' }}
          >
            <LocalShippingOutlined color="primary" />
            <Typography component="h1" variant="h1" sx={{ flex: 1 }}>
              Weather-Aware Truck Routing
            </Typography>
            <ColorModeButton />
          </Stack>
          {tripId ? (
            <ResultsPanel
              analysis={analysis}
              departures={departures}
              selectedRoute={selectedRoute}
              interval={interval}
              onIntervalChange={changeInterval}
              onSelectRoute={selectRoute}
              onSelectCheckpoint={setCheckpointIndex}
              onEdit={editTrip}
              onPlanned={(id, planned) => showTrip(id, draftFromTrip(planned))}
            />
          ) : (
            <TripForm
              initial={draft}
              interval={interval}
              onIntervalChange={changeInterval}
              onPlanned={showTrip}
            />
          )}
        </Stack>
      }
    />
  );
}
