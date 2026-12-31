import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import type { MapMouseEvent } from 'maplibre-gl';
import { useEffect, useRef } from 'react';
import type { Analysis, Heatmap, HeatmapLayer, Route } from '../../api/types';
import { useIsDark } from '../../theme/useIsDark';
import type { Timeline } from '../heatmap/timeline';
import { CheckpointPopup } from './CheckpointPopup';
import { addRouteLayers, LAYER, setRouteData, setSelectedRoute } from './routeLayers';
import { useHeatmapLayer } from './useHeatmapLayer';
import { useMap } from './useMap';
import { useTripFraming } from './useTripFraming';
import { useRouteMarkers, useTruckMarker } from './useMarkers';

/** Half the width of a checkpoint popup, and roughly its height. */
const POPUP_MARGIN = 150;

interface RouteMapProps {
  analysis: Analysis | undefined;
  selectedRoute: Route | undefined;
  onSelectRoute: (routeId: number) => void;
  checkpointIndex: number | null;
  onSelectCheckpoint: (index: number | null) => void;
  heatmap: Heatmap | undefined;
  layer: HeatmapLayer;
  timeline: Timeline;
  /** Height of whatever covers the bottom of the map. */
  bottomInset: number;
}

export function RouteMap({
  analysis,
  selectedRoute,
  onSelectRoute,
  checkpointIndex,
  onSelectCheckpoint,
  heatmap,
  layer,
  timeline,
  bottomInset,
}: RouteMapProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const isDark = useIsDark();
  const { ready, status } = useMap(containerRef, isDark);

  // Order matters: the layers must exist before the hooks below use them.
  useEffect(() => {
    if (ready) addRouteLayers(ready.map, ready.isDark);
  }, [ready]);
  useEffect(() => {
    if (ready) setRouteData(ready.map, analysis);
  }, [ready, analysis]);
  useEffect(() => {
    if (ready) setSelectedRoute(ready.map, selectedRoute);
  }, [ready, selectedRoute]);

  useHeatmapLayer(ready, heatmap, analysis?.routes, layer, timeline);
  useRouteMarkers(ready, analysis, selectedRoute?.id, onSelectRoute);
  useTruckMarker(ready, selectedRoute, timeline);

  useTripFraming(ready, analysis, bottomInset);

  useEffect(() => {
    if (!ready) return;
    const { map } = ready;
    const targets = [LAYER.checkpoints, LAYER.hit];
    const featureAt = (event: MapMouseEvent) =>
      map.queryRenderedFeatures(event.point, { layers: targets })[0];
    const handleClick = (event: MapMouseEvent) => {
      const feature = featureAt(event);
      if (feature?.layer.id === LAYER.checkpoints) {
        onSelectCheckpoint(Number(feature.properties.index));
      } else if (feature) {
        onSelectRoute(Number(feature.properties.routeId));
      }
    };
    const handleMove = (event: MapMouseEvent) => {
      map.getCanvas().style.cursor = featureAt(event) ? 'pointer' : '';
    };
    map.on('click', handleClick);
    map.on('mousemove', handleMove);
    return () => {
      map.off('click', handleClick);
      map.off('mousemove', handleMove);
    };
  }, [ready, onSelectRoute, onSelectCheckpoint]);

  const checkpoint =
    checkpointIndex === null ? undefined : selectedRoute?.checkpoints[checkpointIndex];

  useEffect(() => {
    if (!ready || !checkpoint) return;
    const { map } = ready;
    const center: [number, number] = [checkpoint.longitude, checkpoint.latitude];
    const { x, y } = map.project(center);
    const { clientWidth, clientHeight } = map.getContainer();
    const hidden =
      x < POPUP_MARGIN ||
      x > clientWidth - POPUP_MARGIN ||
      y < POPUP_MARGIN ||
      y > clientHeight - bottomInset;
    // Sit below the middle, because the popup opens upwards.
    if (hidden) map.easeTo({ center, offset: [0, (POPUP_MARGIN - bottomInset) / 2] });
  }, [ready, checkpoint, bottomInset]);

  return (
    <Box
      component="section"
      aria-label="Route map"
      sx={{ position: 'absolute', inset: 0, bgcolor: 'background.default' }}
    >
      <Box ref={containerRef} sx={{ width: 1, height: 1 }} />
      {status !== 'ok' && (
        <Alert severity="warning" sx={{ position: 'absolute', top: 12, left: 12, mr: 8 }}>
          {status === 'unsupported'
            ? 'This browser can’t show the map. The route details still work.'
            : 'The background map couldn’t load. Routes and weather still work.'}
        </Alert>
      )}
      {ready && checkpoint && (
        <CheckpointPopup
          key={`${selectedRoute?.id}-${checkpoint.mile}`}
          ready={ready}
          checkpoint={checkpoint}
          onClose={() => onSelectCheckpoint(null)}
        />
      )}
    </Box>
  );
}
