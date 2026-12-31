import {
  Map as MapLibreMap,
  NavigationControl,
  setWorkerUrl,
  type StyleSpecification,
} from 'maplibre-gl';
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url';
import 'maplibre-gl/dist/maplibre-gl.css';
import { useEffect, useRef, useState, type RefObject } from 'react';

setWorkerUrl(workerUrl);

const STYLE_URLS = {
  light: 'https://tiles.openfreemap.org/styles/positron',
  dark: 'https://tiles.openfreemap.org/styles/dark',
};
/** Routes and weather still make sense without a background, so fall back to plain colour. */
const blankStyle = (isDark: boolean): StyleSpecification => ({
  version: 8,
  sources: {},
  layers: [
    {
      id: 'background',
      type: 'background',
      paint: { 'background-color': isDark ? '#17242a' : '#e4eaec' },
    },
  ],
});
const CONTIGUOUS_US: [number, number, number, number] = [-125, 24, -66, 50];

export type MapStatus = 'ok' | 'no-background' | 'unsupported';

/** A new object after every style load, because loading a style removes all custom layers. */
export interface ReadyMap {
  map: MapLibreMap;
  isDark: boolean;
}

export function useMap(containerRef: RefObject<HTMLDivElement | null>, isDark: boolean) {
  const mapRef = useRef<MapLibreMap | null>(null);
  const themeRef = useRef(isDark);
  const [ready, setReady] = useState<ReadyMap | null>(null);
  const [status, setStatus] = useState<MapStatus>('ok');

  useEffect(() => {
    if (!containerRef.current) return;
    let map: MapLibreMap;
    try {
      map = new MapLibreMap({
        container: containerRef.current,
        style: themeRef.current ? STYLE_URLS.dark : STYLE_URLS.light,
        bounds: CONTIGUOUS_US,
        fitBoundsOptions: { padding: 24 },
        attributionControl: {
          compact: true,
          customAttribution:
            'Weather: <a href="https://open-meteo.com/" target="_blank" rel="noopener">Open-Meteo</a> | Routes © TomTom',
        },
      });
    } catch {
      queueMicrotask(() => setStatus('unsupported'));
      return;
    }
    mapRef.current = map;
    map.addControl(new NavigationControl({ visualizePitch: false }), 'top-right');
    map.dragRotate.disable();
    map.touchZoomRotate.disableRotation();

    let styleLoaded = false;
    map.on('style.load', () => {
      styleLoaded = true;
      setReady({ map, isDark: themeRef.current });
    });
    map.on('styledataloading', () => {
      styleLoaded = false;
    });
    map.on('error', () => {
      // One missing tile is harmless. This handles a background that never arrived.
      if (styleLoaded) return;
      setStatus('no-background');
      map.setStyle(blankStyle(themeRef.current), { diff: false });
    });
    return () => {
      mapRef.current = null;
      setReady(null);
      map.remove();
    };
  }, [containerRef]);

  useEffect(() => {
    if (themeRef.current === isDark) return;
    themeRef.current = isDark;
    mapRef.current?.setStyle(isDark ? STYLE_URLS.dark : STYLE_URLS.light, {
      diff: false,
    });
  }, [isDark]);

  // While a new style loads, the old map object cannot accept layers.
  return { ready: ready?.isDark === isDark ? ready : null, status };
}
