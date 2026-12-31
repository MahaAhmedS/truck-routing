import { describe, expect, it } from 'vitest';
import type { DepartureComparison, DepartureOption } from '../../api/types';
import { clockParts } from '../../lib/format';
import { describeOption, headline } from './describe';

const ZONE = 'America/Los_Angeles';
const NONE = { low: 0, moderate: 0, high: 0, severe: 0, no_travel: 0, unknown: 0 };

function option(changes: Partial<DepartureOption> = {}): DepartureOption {
  return {
    wait_hours: 0,
    departure_at: '2026-12-31T18:00:00Z',
    arrival_at: '2026-12-31T23:42:00Z',
    is_safe: true,
    route_id: 1,
    route_name: 'Route B',
    miles_by_level: { ...NONE, low: 282.3, severe: 12.5 },
    ...changes,
  };
}

function comparison(best: DepartureOption): DepartureComparison {
  return { best_wait_hours: best.wait_hours, reason: '', options: [option(), best] };
}

describe('headline', () => {
  it('names the better time where the trip starts', () => {
    const later = option({ wait_hours: 12, departure_at: '2027-01-01T06:00:00Z' });
    expect(headline(comparison(later), ZONE)).toBe('Leave Thu 10:00 PM PST instead');
  });

  it('keeps the planned time when nothing later is better', () => {
    const planned = { best_wait_hours: 0, reason: '', options: [option()] };
    expect(headline(planned, ZONE)).toBe('Leave at your planned time');
  });

  it('never calls an unsafe time a good one', () => {
    const closed = option({ is_safe: false });
    expect(headline({ best_wait_hours: 0, reason: '', options: [closed] }, ZONE)).toBe(
      'No safe time to leave yet',
    );
  });
});

describe('describeOption', () => {
  it('says in words everything the bar shows', () => {
    expect(describeOption(option(), ZONE, true)).toBe(
      'Thu 10 AM PST, planned time, best time, Route B, Low 282 mi, Severe 13 mi',
    );
  });

  it('says when no route is safe', () => {
    const closed = option({
      wait_hours: 3,
      is_safe: false,
      miles_by_level: { ...NONE, no_travel: 40 },
    });
    expect(describeOption(closed, ZONE, false)).toContain(
      '3 hours later, no safe route, No Travel 40 mi',
    );
  });
});

describe('clockParts', () => {
  it('drops the minutes only on the hour', () => {
    expect(clockParts('2026-12-31T18:00:00Z', ZONE)).toEqual(['10', 'AM']);
    expect(clockParts('2026-12-31T20:05:00Z', ZONE)).toEqual(['12:05', 'PM']);
  });
});
