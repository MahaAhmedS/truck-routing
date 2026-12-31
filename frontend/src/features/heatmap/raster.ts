import type { Heatmap, Position } from '../../api/types';
import { LEVELS, RISK } from '../../lib/risk';

/** The API sends severity (0 to 5) times 50. */
const SCORE_SCALE = 50;
const MAX_SCORE = 5 * SCORE_SCALE;
const MAX_PIXELS_PER_SIDE = 320;

/** Points that colour each pixel. The furthest one always has no weight: see below. */
const NEAREST = 12;
const MILES_PER_DEGREE = 69;
/** How far the heatmap reaches either side of a route. */
const MIN_REACH_MILES = 30;
const REACH_SHARE_OF_TRIP = 0.045;
/** Share of the reach that is fully coloured before the edge fades out. */
const SOLID = 0.6;
const MAX_PATH_POINTS = 90;

export interface Raster {
  width: number;
  height: number;
  /** Clockwise from the top left, as MapLibre expects. */
  corners: [Position, Position, Position, Position];
  /** Offsets into the RGBA buffer of the pixels inside the corridor. */
  offsets: Uint32Array;
  /** The nearest forecast points for each pixel, and how much each one counts. */
  neighbours: Uint16Array;
  weights: Float32Array;
  fade: Float32Array;
  perPixel: number;
  pointCount: number;
}

const toMercator = (latitude: number) =>
  Math.log(Math.tan(Math.PI / 4 + (latitude * Math.PI) / 360));
const fromMercator = (y: number) =>
  ((2 * Math.atan(Math.exp(y)) - Math.PI / 2) * 180) / Math.PI;

/**
 * Work out once which forecast points colour each pixel, so drawing an hour is only arithmetic.
 * Points are dense along the roads and sparse beside them, so each pixel blends its nearest
 * few by distance.
 */
export function prepareRaster(
  { points, spacing_miles }: Heatmap,
  paths: Position[][],
): Raster {
  const lines = paths.map(thin);
  const all = lines.flat();
  const longitudes = all.map(([longitude]) => longitude);
  const latitudes = all.map(([, latitude]) => latitude);
  const south = Math.min(...latitudes);
  const north = Math.max(...latitudes);
  const west = Math.min(...longitudes);
  const east = Math.max(...longitudes);
  const shrink = Math.cos((((south + north) / 2) * Math.PI) / 180);
  const extent = Math.hypot(north - south, (east - west) * shrink) * MILES_PER_DEGREE;
  const reach = Math.max(MIN_REACH_MILES, extent * REACH_SHARE_OF_TRIP);

  const latPad = (reach * 1.15) / MILES_PER_DEGREE;
  const lonPad = latPad / shrink;
  const [left, right] = [west - lonPad, east + lonPad];
  const [bottom, top] = [south - latPad, north + latPad];
  const yTop = toMercator(top);
  const mapWidth = ((right - left) * Math.PI) / 180;
  const mapHeight = yTop - toMercator(bottom);
  const scale = MAX_PIXELS_PER_SIDE / Math.max(mapWidth, mapHeight);
  const width = Math.max(2, Math.round(mapWidth * scale));
  const height = Math.max(2, Math.round(mapHeight * scale));
  const longitudeOf = (x: number) => left + ((x + 0.5) / width) * (right - left);
  const latitudeOf = (y: number) => fromMercator(yTop - ((y + 0.5) / height) * mapHeight);

  const roadDistance = new Float32Array(width * height);
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      roadDistance[y * width + x] = milesToLines(longitudeOf(x), latitudeOf(y), lines);
    }
  }
  const outside = reachableFromEdge(
    width,
    height,
    (i) => (roadDistance[i] as number) > reach * SOLID,
  );

  const perPixel = Math.min(NEAREST, points.length);
  const softening = (spacing_miles * 0.5) ** 2;
  const offsets: number[] = [];
  const neighbours: number[] = [];
  const weights: number[] = [];
  const fade: number[] = [];
  const nearest = new Int32Array(perPixel);
  const distances = new Float64Array(perPixel);

  for (let y = 0; y < height; y++) {
    const latitude = latitudeOf(y);
    const milesPerLon = MILES_PER_DEGREE * Math.cos((latitude * Math.PI) / 180);
    for (let x = 0; x < width; x++) {
      const index = y * width + x;
      const distance = roadDistance[index] as number;
      if (outside[index] && distance >= reach) continue;
      // Land enclosed by the routes is always coloured. A gap there would look like safe weather.
      fade.push(outside[index] ? 1 - smoothstep(reach * SOLID, reach, distance) : 1);
      offsets.push(index * 4);

      const longitude = longitudeOf(x);
      distances.fill(Infinity);
      points.forEach(([pointLongitude, pointLatitude], i) => {
        const dx = (pointLongitude - longitude) * milesPerLon;
        const dy = (pointLatitude - latitude) * MILES_PER_DEGREE;
        insertNearest(distances, nearest, dx * dx + dy * dy, i);
      });
      const furthest = Math.sqrt(distances[perPixel - 1] as number);
      for (let slot = 0; slot < perPixel; slot++) {
        const squared = distances[slot] as number;
        // Weights reach zero at the furthest point. Without that, colours would jump wherever
        // one point replaces another among the nearest.
        const closeness = perPixel > 1 ? 1 - Math.sqrt(squared) / furthest : 1;
        neighbours.push(nearest[slot] as number);
        weights.push(closeness ** 2 / (squared + softening));
      }
    }
  }

  return {
    width,
    height,
    corners: [
      [left, top],
      [right, top],
      [right, bottom],
      [left, bottom],
    ],
    offsets: Uint32Array.from(offsets),
    neighbours: Uint16Array.from(neighbours),
    weights: Float32Array.from(weights),
    fade: Float32Array.from(fade),
    perPixel,
    pointCount: points.length,
  };
}

/** The outline needs far less detail than the road itself. */
function thin(path: Position[]): Position[] {
  const step = Math.max(1, Math.ceil(path.length / MAX_PATH_POINTS));
  return path.filter((_, i) => i % step === 0 || i === path.length - 1);
}

function milesToLines(longitude: number, latitude: number, lines: Position[][]): number {
  const milesPerLon = MILES_PER_DEGREE * Math.cos((latitude * Math.PI) / 180);
  let best = Infinity;
  for (const line of lines) {
    let [ax, ay] = [Infinity, Infinity];
    for (const [pointLongitude, pointLatitude] of line) {
      const bx = (pointLongitude - longitude) * milesPerLon;
      const by = (pointLatitude - latitude) * MILES_PER_DEGREE;
      if (ax !== Infinity) {
        const dx = bx - ax;
        const dy = by - ay;
        const length = dx * dx + dy * dy;
        const t =
          length > 0 ? Math.min(Math.max(-(ax * dx + ay * dy) / length, 0), 1) : 0;
        best = Math.min(best, (ax + t * dx) ** 2 + (ay + t * dy) ** 2);
      }
      ax = bx;
      ay = by;
    }
  }
  return Math.sqrt(best);
}

/** Flood fill from the border through open pixels. Open pixels it misses are enclosed. */
function reachableFromEdge(
  width: number,
  height: number,
  isOpen: (index: number) => boolean,
): Uint8Array {
  const reached = new Uint8Array(width * height);
  const stack: number[] = [];
  const visit = (x: number, y: number) => {
    const index = y * width + x;
    if (x < 0 || y < 0 || x >= width || y >= height || reached[index] || !isOpen(index))
      return;
    reached[index] = 1;
    stack.push(index);
  };
  for (let x = 0; x < width; x++) {
    visit(x, 0);
    visit(x, height - 1);
  }
  for (let y = 0; y < height; y++) {
    visit(0, y);
    visit(width - 1, y);
  }
  while (stack.length > 0) {
    const index = stack.pop() as number;
    const x = index % width;
    const y = (index - x) / width;
    visit(x + 1, y);
    visit(x - 1, y);
    visit(x, y + 1);
    visit(x, y - 1);
  }
  return reached;
}

/** Keep `distances` sorted, dropping the furthest entry when a nearer one arrives. */
function insertNearest(
  distances: Float64Array,
  indexes: Int32Array,
  distance: number,
  index: number,
): void {
  let slot = distances.length - 1;
  if (distance >= (distances[slot] as number)) return;
  while (slot > 0 && (distances[slot - 1] as number) > distance) {
    distances[slot] = distances[slot - 1] as number;
    indexes[slot] = indexes[slot - 1] as number;
    slot--;
  }
  distances[slot] = distance;
  indexes[slot] = index;
}

function smoothstep(from: number, to: number, value: number): number {
  const t = Math.min(Math.max((value - from) / (to - from), 0), 1);
  return t * t * (3 - 2 * t);
}

const PALETTE = buildPalette();

/** RGBA for every score. Each level's own colour sits in the middle of its band. */
function buildPalette(): Uint8ClampedArray {
  const colors = LEVELS.map((level) => {
    const hex = RISK[level].color;
    return [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)) as [
      number,
      number,
      number,
    ];
  });
  const palette = new Uint8ClampedArray((MAX_SCORE + 1) * 4);
  for (let score = 0; score <= MAX_SCORE; score++) {
    const severity = score / SCORE_SCALE;
    const position = Math.min(Math.max(severity - 0.5, 0), colors.length - 1);
    const from = Math.floor(position);
    const to = Math.min(from + 1, colors.length - 1);
    const t = position - from;
    for (let channel = 0; channel < 3; channel++) {
      const a = colors[from]?.[channel as 0 | 1 | 2] ?? 0;
      const b = colors[to]?.[channel as 0 | 1 | 2] ?? 0;
      palette[score * 4 + channel] = a + (b - a) * t;
    }
    // Calm weather stays faint so that trouble stands out.
    palette[score * 4 + 3] = 70 + 125 * Math.min(severity / 2.5, 1);
  }
  return palette;
}

/** Colour the corridor for an hour. Fractional hours blend the two around them. */
export function paintRaster(
  pixels: Uint8ClampedArray,
  raster: Raster,
  scores: ArrayLike<number>,
  hour: number,
): void {
  const { offsets, neighbours, weights, fade, perPixel, pointCount } = raster;
  const lastHour = scores.length / pointCount - 1;
  const before = Math.min(Math.max(Math.floor(hour), 0), lastHour);
  const after = Math.min(before + 1, lastHour);
  const t = Math.min(Math.max(hour - before, 0), 1);
  const beforeStart = before * pointCount;
  const afterStart = after * pointCount;

  for (let pixel = 0; pixel < offsets.length; pixel++) {
    let sum = 0;
    let weight = 0;
    for (let slot = pixel * perPixel; slot < (pixel + 1) * perPixel; slot++) {
      const point = neighbours[slot] as number;
      const a = scores[beforeStart + point] as number;
      const b = scores[afterStart + point] as number;
      if (a < 0 || b < 0) continue;
      const w = weights[slot] as number;
      sum += (a + (b - a) * t) * w;
      weight += w;
    }
    const offset = offsets[pixel] as number;
    if (weight === 0) {
      pixels[offset + 3] = 0;
      continue;
    }
    const color = Math.round(sum / weight) * 4;
    pixels[offset] = PALETTE[color] as number;
    pixels[offset + 1] = PALETTE[color + 1] as number;
    pixels[offset + 2] = PALETTE[color + 2] as number;
    pixels[offset + 3] = (PALETTE[color + 3] as number) * (fade[pixel] as number);
  }
}
