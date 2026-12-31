import { useEffect, useRef } from 'react';
import type { Analysis } from '../../api/types';
import { boundsOf } from './geometry';
import type { ReadyMap } from './useMap';

/**
 * Keeps the whole trip in view, including when the map changes size, until the driver moves
 * the map. After that the view is theirs, until another trip is opened.
 */
export function useTripFraming(
  ready: ReadyMap | null,
  analysis: Analysis | undefined,
  bottomInset: number,
) {
  const framedTrip = useRef<string>(undefined);
  const movedByDriver = useRef(false);

  useEffect(() => {
    if (!ready || !analysis) return;
    const { map } = ready;
    const bounds = boundsOf(analysis.routes);

    const frame = (duration: number) => {
      const { clientWidth, clientHeight } = map.getContainer();
      const free = clientHeight - bottomInset;
      // Room for labels and buttons, but never most of a small map.
      const side = Math.min(48, clientWidth * 0.12);
      const edge = Math.min(48, free * 0.15);
      map.fitBounds(bounds, {
        padding: { top: edge, bottom: bottomInset + edge, left: side, right: side },
        duration,
      });
    };
    const keepFramed = () => {
      if (!movedByDriver.current) frame(0);
    };
    const noteMove = (event: { originalEvent?: unknown }) => {
      if (event.originalEvent) movedByDriver.current = true;
    };

    if (framedTrip.current !== analysis.trip.id) {
      framedTrip.current = analysis.trip.id;
      movedByDriver.current = false;
      frame(600);
    }
    map.on('resize', keepFramed);
    map.on('movestart', noteMove);
    return () => {
      map.off('resize', keepFramed);
      map.off('movestart', noteMove);
    };
  }, [ready, analysis, bottomInset]);
}
