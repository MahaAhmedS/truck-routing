import type { Position, Route } from '../../api/types';

/** Where the truck is, a number of seconds after departure. */
export function positionAt(route: Route, seconds: number): Position {
  const { path, path_seconds: times } = route;
  let low = 0;
  let high = times.length - 1;
  while (low < high) {
    const middle = (low + high) >> 1;
    if ((times[middle] as number) < seconds) low = middle + 1;
    else high = middle;
  }
  const after = path[low] as Position;
  const before = path[Math.max(low - 1, 0)] as Position;
  const start = times[Math.max(low - 1, 0)] as number;
  const span = (times[low] as number) - start;
  const t = span > 0 ? Math.min(Math.max((seconds - start) / span, 0), 1) : 1;
  return [before[0] + (after[0] - before[0]) * t, before[1] + (after[1] - before[1]) * t];
}

export function boundsOf(routes: Route[]): [number, number, number, number] {
  const bounds: [number, number, number, number] = [180, 90, -180, -90];
  for (const { path } of routes) {
    for (const [longitude, latitude] of path) {
      bounds[0] = Math.min(bounds[0], longitude);
      bounds[1] = Math.min(bounds[1], latitude);
      bounds[2] = Math.max(bounds[2], longitude);
      bounds[3] = Math.max(bounds[3], latitude);
    }
  }
  return bounds;
}

/** A spot for the route's label where it runs furthest from the other routes. */
export function labelPosition(route: Route, routes: Route[]): Position {
  const others = routes.filter((other) => other.id !== route.id);
  const sample = (r: Route, t: number) => positionAt(r, r.duration_seconds * t);
  const otherPoints = others.flatMap((other) =>
    Array.from({ length: 41 }, (_, i) => sample(other, i / 40)),
  );
  let best = sample(route, 0.5);
  let bestDistance = -1;
  for (const t of [0.5, 0.4, 0.6, 0.3, 0.7, 0.2, 0.8]) {
    const point = sample(route, t);
    const distance = Math.min(
      ...otherPoints.map((p) => Math.hypot(p[0] - point[0], p[1] - point[1])),
      1000,
    );
    if (distance > bestDistance * 1.05) {
      best = point;
      bestDistance = distance;
    }
  }
  return best;
}
