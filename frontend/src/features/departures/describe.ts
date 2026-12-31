import type { DepartureComparison, DepartureOption } from '../../api/types';
import { formatMiles, formatTime } from '../../lib/format';
import { LEVELS, RISK } from '../../lib/risk';

export function waitText({ wait_hours }: DepartureOption): string {
  return wait_hours === 0 ? 'planned time' : `${wait_hours} hours later`;
}

export function headline(
  { best_wait_hours, options }: DepartureComparison,
  timeZone: string,
): string {
  const best = options.find((option) => option.wait_hours === best_wait_hours);
  if (!best) return '';
  if (!best.is_safe) return 'No safe time to leave yet';
  return best_wait_hours === 0
    ? 'Leave at your planned time'
    : `Leave ${formatTime(best.departure_at, timeZone)} instead`;
}

/** Everything a bar shows, in words. It holds the visible label, so voice control finds it. */
export function describeOption(
  option: DepartureOption,
  timeZone: string,
  best: boolean,
): string {
  const risk = ([...LEVELS, 'unknown'] as const)
    .filter((level) => option.miles_by_level[level] > 0)
    .map((level) => `${RISK[level].label} ${formatMiles(option.miles_by_level[level])}`)
    .join(', ');
  return [
    formatTime(option.departure_at, timeZone).replace(':00', ''),
    waitText(option),
    ...(best ? ['best time'] : []),
    option.is_safe ? option.route_name : 'no safe route',
    risk,
  ].join(', ');
}
