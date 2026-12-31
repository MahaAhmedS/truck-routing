import type { FeatureCollection, LineString, Point } from 'geojson';
import type {
  ExpressionSpecification,
  GeoJSONSource,
  Map as MapLibreMap,
} from 'maplibre-gl';
import type { Analysis, Route } from '../../api/types';
import { RISK } from '../../lib/risk';

export const LAYER = {
  casing: 'route-casing',
  others: 'route-others',
  selected: 'route-selected',
  hit: 'route-hit',
  checkpoints: 'checkpoints',
} as const;
const SOURCE = { segments: 'route-segments', checkpoints: 'checkpoints' } as const;

const RISK_COLOR = [
  'match',
  ['get', 'level'],
  ...Object.entries(RISK).flatMap(([level, { color }]) => [level, color]),
  RISK.unknown.color,
] as unknown as ExpressionSpecification;

export interface SegmentProperties {
  routeId: number;
  level: string;
}

function segmentFeatures(
  routes: Route[],
): FeatureCollection<LineString, SegmentProperties> {
  return {
    type: 'FeatureCollection',
    features: routes.flatMap((route) =>
      route.risk_segments.map((segment) => ({
        type: 'Feature' as const,
        properties: { routeId: route.id, level: segment.level },
        geometry: { type: 'LineString' as const, coordinates: segment.coordinates },
      })),
    ),
  };
}

function checkpointFeatures(route: Route | undefined): FeatureCollection<Point> {
  return {
    type: 'FeatureCollection',
    features: (route?.checkpoints ?? []).map((checkpoint, index) => ({
      type: 'Feature' as const,
      properties: { index, level: checkpoint.level },
      geometry: {
        type: 'Point' as const,
        coordinates: [checkpoint.longitude, checkpoint.latitude],
      },
    })),
  };
}

/** Add the empty sources and layers. Needed after every style load. */
export function addRouteLayers(map: MapLibreMap, isDark: boolean): void {
  if (map.getSource(SOURCE.segments)) return;
  const empty = { type: 'FeatureCollection' as const, features: [] };
  map.addSource(SOURCE.segments, { type: 'geojson', data: empty });
  map.addSource(SOURCE.checkpoints, { type: 'geojson', data: empty });

  const outline = isDark ? '#0b1215' : '#ffffff';
  const layout = { 'line-cap': 'round', 'line-join': 'round' } as const;
  const none: ExpressionSpecification = ['==', ['get', 'routeId'], -1];
  map.addLayer({
    id: LAYER.others,
    type: 'line',
    source: SOURCE.segments,
    layout,
    paint: { 'line-color': RISK_COLOR, 'line-width': 3.5, 'line-opacity': 0.6 },
  });
  map.addLayer({
    id: LAYER.casing,
    type: 'line',
    source: SOURCE.segments,
    layout,
    filter: none,
    paint: { 'line-color': outline, 'line-width': 10 },
  });
  map.addLayer({
    id: LAYER.selected,
    type: 'line',
    source: SOURCE.segments,
    layout,
    filter: none,
    paint: { 'line-color': RISK_COLOR, 'line-width': 6 },
  });
  // A wide invisible line that is easy to tap.
  map.addLayer({
    id: LAYER.hit,
    type: 'line',
    source: SOURCE.segments,
    paint: { 'line-color': '#000000', 'line-width': 22, 'line-opacity': 0 },
  });
  map.addLayer({
    id: LAYER.checkpoints,
    type: 'circle',
    source: SOURCE.checkpoints,
    paint: {
      'circle-color': RISK_COLOR,
      'circle-radius': ['interpolate', ['linear'], ['zoom'], 3, 3, 6, 5.5, 9, 8],
      'circle-stroke-color': isDark ? '#ffffff' : '#10202a',
      'circle-stroke-width': 1.5,
    },
  });
}

export function setRouteData(map: MapLibreMap, analysis: Analysis | undefined): void {
  map
    .getSource<GeoJSONSource>(SOURCE.segments)
    ?.setData(segmentFeatures(analysis?.routes ?? []));
}

export function setSelectedRoute(map: MapLibreMap, route: Route | undefined): void {
  const isSelected: ExpressionSpecification = ['==', ['get', 'routeId'], route?.id ?? -1];
  map.setFilter(LAYER.others, ['!', isSelected]);
  map.setFilter(LAYER.casing, isSelected);
  map.setFilter(LAYER.selected, isSelected);
  map.getSource<GeoJSONSource>(SOURCE.checkpoints)?.setData(checkpointFeatures(route));
}
