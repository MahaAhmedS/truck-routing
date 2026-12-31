import type { Checkpoint } from '../../api/types';

const NAMES: Record<string, string> = { wind: 'wind', rain: 'rain', snow: 'snow' };

export function describeWeather({ weather }: Checkpoint): string {
  if (!weather) return 'No forecast for this time';
  const parts = [
    `Wind ${Math.round(weather.wind_mph)} mph, gusts ${Math.round(weather.gust_mph)}`,
  ];
  if (weather.rain_in_per_hour > 0) {
    parts.push(`rain ${weather.rain_in_per_hour.toFixed(2)} in/hr`);
  }
  if (weather.snow_in_per_hour > 0) {
    parts.push(`snow ${weather.snow_in_per_hour.toFixed(1)} in/hr`);
  }
  return parts.join(' · ');
}

/** Why a checkpoint is above Low, or null when there is nothing to explain. */
export function describeCause({ drivers, raised_by_load }: Checkpoint): string | null {
  if (drivers.length === 0) return null;
  const causes = drivers.map((driver) => NAMES[driver] ?? driver).join(' and ');
  return `Because of ${causes}${raised_by_load ? ' with this load weight' : ''}`;
}
