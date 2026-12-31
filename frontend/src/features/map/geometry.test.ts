import { expect, test } from 'vitest';
import type { Position, Route } from '../../api/types';
import { boundsOf, labelPosition, positionAt } from './geometry';

function route(id: number, path: Position[], path_seconds: number[]): Route {
  return {
    id,
    path,
    path_seconds,
    duration_seconds: path_seconds.at(-1) ?? 0,
  } as Route;
}

const straight = route(
  0,
  [
    [-100, 40],
    [-98, 40],
    [-96, 40],
  ],
  [0, 100, 400],
);
const detour = route(
  1,
  [
    [-100, 40],
    [-98, 44],
    [-96, 40],
  ],
  [0, 200, 400],
);

test('the truck follows the route’s own timing', () => {
  expect(positionAt(straight, 0)).toEqual([-100, 40]);
  expect(positionAt(straight, 50)).toEqual([-99, 40]);
  expect(positionAt(straight, 250)).toEqual([-97, 40]);
});

test('the truck waits at the destination after arriving', () => {
  expect(positionAt(straight, 99_999)).toEqual([-96, 40]);
});

test('bounds include every route', () => {
  expect(boundsOf([straight, detour])).toEqual([-100, 40, -96, 44]);
});

test('labels sit where routes are apart', () => {
  expect(labelPosition(detour, [straight, detour])).toEqual([-98, 44]);
});
