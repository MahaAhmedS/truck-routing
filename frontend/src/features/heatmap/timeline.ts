import { useSyncExternalStore } from 'react';

export interface Timeline {
  get: () => number;
  set: (hour: number) => void;
  subscribe: (listener: () => void) => () => void;
}

/**
 * The hour shown by the slider, kept outside React state. The map listens to it directly,
 * so dragging never re-renders the page.
 */
export function createTimeline(): Timeline {
  let hour = 0;
  const listeners = new Set<() => void>();
  return {
    get: () => hour,
    set: (next) => {
      if (next === hour) return;
      hour = next;
      for (const listener of listeners) listener();
    },
    subscribe: (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
  };
}

export function useTimelineHour(timeline: Timeline): number {
  return useSyncExternalStore(timeline.subscribe, timeline.get);
}
