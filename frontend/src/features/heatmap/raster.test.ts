import { expect, test } from 'vitest';
import type { Heatmap } from '../../api/types';
import { paintRaster, prepareRaster } from './raster';

const points = Array.from({ length: 49 }, (_, i): [number, number] => [
  -100 + (i % 7) * 0.4,
  40 + Math.floor(i / 7) * 0.3,
]);
const flat = (first: number, second: number) => [
  ...points.map(() => first),
  ...points.map(() => second),
];

// Two routes that part and meet again around the middle of the grid.
const paths: [number, number][][] = [
  [
    [-100, 40.9],
    [-98.8, 42.4],
    [-97.6, 40.9],
  ],
  [
    [-100, 40.9],
    [-98.8, 39.4],
    [-97.6, 40.9],
  ],
];

function heatmap(scores: number[]): Heatmap {
  return {
    start_at: '2026-12-31T00:00:00Z',
    hours: 1,
    points,
    spacing_miles: 21,
    layers: { risk: scores, wind: scores, rain: scores, snow: scores },
  };
}

function centerColor(scores: number[], hour: number) {
  const data = heatmap(scores);
  const raster = prepareRaster(data, paths);
  const pixels = new Uint8ClampedArray(raster.width * raster.height * 4);
  paintRaster(pixels, raster, data.layers.risk, hour);
  const center =
    (Math.floor(raster.height / 2) * raster.width + Math.floor(raster.width / 2)) * 4;
  return [...pixels.slice(center, center + 4)];
}

test('the middle of each band uses that level’s own colour', () => {
  expect(centerColor(flat(25, 25), 0).slice(0, 3)).toEqual([0x2f, 0x9e, 0x77]);
  expect(centerColor(flat(175, 175), 0).slice(0, 3)).toEqual([0xcc, 0x2b, 0x2b]);
});

test('moving between hours blends them', () => {
  const [start] = centerColor(flat(25, 175), 0);
  const [middle] = centerColor(flat(25, 175), 0.5);
  const [end] = centerColor(flat(25, 175), 1);
  expect(middle).toBeGreaterThan(start as number);
  expect(end).toBe(0xcc);
});

test('one bad point stands out from calm surroundings', () => {
  const scores = flat(25, 25);
  scores[24] = 175; // The middle point is Severe and everything around it is Low.
  const [red, green] = centerColor(scores, 0);
  const [calmRed, calmGreen] = centerColor(flat(25, 25), 0);
  expect(red).toBeGreaterThan((calmRed as number) + 60);
  expect(green).not.toBe(calmGreen);
});

test('missing forecasts are left blank instead of looking calm', () => {
  expect(centerColor(flat(-1, -1), 0)[3]).toBe(0);
});

test('land enclosed by the routes is fully coloured', () => {
  const calm = centerColor(flat(25, 25), 0);
  const storm = centerColor(flat(225, 225), 0);
  // 104 and 195 are the palette's own opacities: nothing has been faded.
  expect(storm[3]).toBe(195);
  expect(calm[3]).toBeGreaterThan(90);
});

test('the corridor fades to nothing at the edge of the image', () => {
  const data = heatmap(flat(250, 250));
  const raster = prepareRaster(data, paths);
  const pixels = new Uint8ClampedArray(raster.width * raster.height * 4);
  paintRaster(pixels, raster, data.layers.risk, 0);
  expect(pixels[3]).toBe(0);
  expect(pixels.at(-1)).toBe(0);
});
