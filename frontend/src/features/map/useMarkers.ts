import { Marker } from 'maplibre-gl';
import { useEffect } from 'react';
import type { Analysis, Route } from '../../api/types';
import { formatDuration } from '../../lib/format';
import type { Timeline } from '../heatmap/timeline';
import { labelPosition, positionAt } from './geometry';
import './markers.css';
import type { ReadyMap } from './useMap';

const TRUCK_ICON =
  '<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path fill="currentColor" d="M3 5h11a1 1 0 0 1 1 1v3h3.2a1 1 0 0 1 .8.4l2.3 3a1 1 0 0 1 .2.6V17h-2.1a2.75 2.75 0 0 1-5.4 0H9.6a2.75 2.75 0 0 1-5.4 0H2V6a1 1 0 0 1 1-1Zm4 10a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3Zm9.7 0a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3ZM15 10.8v2.4h4.2l-1.8-2.4H15Z"/></svg>';

function element(tag: string, className: string, label?: string): HTMLElement {
  const node = document.createElement(tag);
  node.className = className;
  if (label) node.setAttribute('aria-label', label);
  return node;
}

/** Origin and destination pins, and a clickable label on each route. */
export function useRouteMarkers(
  ready: ReadyMap | null,
  analysis: Analysis | undefined,
  selectedId: number | undefined,
  onSelect: (routeId: number) => void,
) {
  useEffect(() => {
    if (!ready || !analysis) return;
    const { origin, destination } = analysis.trip;
    const markers = [
      new Marker({ element: element('div', 'map-stop map-stop--origin') }).setLngLat([
        origin.longitude,
        origin.latitude,
      ]),
      new Marker({ element: element('div', 'map-stop map-stop--destination') }).setLngLat(
        [destination.longitude, destination.latitude],
      ),
    ];
    for (const route of analysis.routes) {
      const label = element(
        'button',
        'map-route-label',
        `${route.name} ${formatDuration(route.duration_seconds)}`,
      );
      label.classList.toggle('is-selected', route.id === selectedId);
      const letter = document.createElement('strong');
      letter.textContent = route.name.replace('Route ', '');
      const duration = document.createElement('span');
      duration.textContent = ` ${formatDuration(route.duration_seconds)}`;
      label.append(letter, duration);
      label.addEventListener('click', (event) => {
        event.stopPropagation();
        onSelect(route.id);
      });
      markers.push(
        new Marker({ element: label, offset: [0, -20] }).setLngLat(
          labelPosition(route, analysis.routes),
        ),
      );
    }
    for (const marker of markers) marker.addTo(ready.map);
    return () => markers.forEach((marker) => marker.remove());
  }, [ready, analysis, selectedId, onSelect]);
}

/** Moves with the slider, without going through React. */
export function useTruckMarker(
  ready: ReadyMap | null,
  route: Route | undefined,
  timeline: Timeline,
) {
  useEffect(() => {
    if (!ready || !route) return;
    const node = element('div', 'map-truck', 'Truck position at the selected time');
    node.setAttribute('role', 'img');
    node.innerHTML = TRUCK_ICON;
    const place = () => positionAt(route, timeline.get() * 3600);
    const marker = new Marker({ element: node }).setLngLat(place()).addTo(ready.map);
    const stop = timeline.subscribe(() => marker.setLngLat(place()));
    return () => {
      stop();
      marker.remove();
    };
  }, [ready, route, timeline]);
}
