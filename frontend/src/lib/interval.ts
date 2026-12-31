import type { Interval } from '../api/types';

export const INTERVALS: Interval[] = [10, 25, 50];

export function parseInterval(value: string | null): Interval {
  return INTERVALS.find((interval) => String(interval) === value) ?? 25;
}
