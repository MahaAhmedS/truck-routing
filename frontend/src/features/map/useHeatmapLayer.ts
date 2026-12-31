import type { CanvasSource } from 'maplibre-gl';
import { useEffect, useMemo } from 'react';
import type { Heatmap, HeatmapLayer, Route } from '../../api/types';
import { paintRaster, prepareRaster } from '../heatmap/raster';
import type { Timeline } from '../heatmap/timeline';
import { LAYER } from './routeLayers';
import type { ReadyMap } from './useMap';

const ID = 'weather-heatmap';

/**
 * Draws the forecast on a canvas under the routes. A slider move repaints that canvas at
 * most once per frame: no network request, no React render and no new map data.
 */
export function useHeatmapLayer(
  ready: ReadyMap | null,
  heatmap: Heatmap | undefined,
  routes: Route[] | undefined,
  layer: HeatmapLayer,
  timeline: Timeline,
) {
  const raster = useMemo(
    () =>
      heatmap &&
      routes &&
      prepareRaster(
        heatmap,
        routes.map((route) => route.path),
      ),
    [heatmap, routes],
  );

  useEffect(() => {
    if (!ready || !heatmap || !raster) return;
    const { map } = ready;
    const canvas = document.createElement('canvas');
    canvas.width = raster.width;
    canvas.height = raster.height;
    const context = canvas.getContext('2d');
    if (!context) return;
    const image = context.createImageData(raster.width, raster.height);
    const scores = Int16Array.from(heatmap.layers[layer]);

    const paint = () => {
      paintRaster(image.data, raster, scores, timeline.get());
      context.putImageData(image, 0, 0);
    };
    paint();
    map.addSource(ID, {
      type: 'canvas',
      canvas,
      coordinates: raster.corners,
      animate: false,
    });
    map.addLayer(
      {
        id: ID,
        type: 'raster',
        source: ID,
        paint: { 'raster-fade-duration': 0, 'raster-resampling': 'linear' },
      },
      LAYER.others,
    );

    let frame = 0;
    const stop = timeline.subscribe(() => {
      frame ||= requestAnimationFrame(() => {
        frame = 0;
        paint();
        const source = map.getSource<CanvasSource>(ID);
        // Uploads the canvas once, then lets the map go idle.
        source?.play();
        source?.pause();
      });
    });
    return () => {
      stop();
      cancelAnimationFrame(frame);
      // After a theme change the style has already dropped these.
      if (map.getLayer(ID)) map.removeLayer(ID);
      if (map.getSource(ID)) map.removeSource(ID);
    };
  }, [ready, heatmap, raster, layer, timeline]);
}
