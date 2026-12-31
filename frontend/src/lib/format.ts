export function formatDuration(seconds: number): string {
  const minutes = Math.round(seconds / 60);
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  if (hours === 0) return `${rest} min`;
  return rest === 0 ? `${hours} h` : `${hours} h ${rest} min`;
}

export function formatMiles(miles: number): string {
  return `${Math.round(miles).toLocaleString('en-US')} mi`;
}

export function formatPounds(pounds: number): string {
  return `${pounds.toLocaleString('en-US')} lb`;
}

/** For example "Thu 2:40 PM CST". */
export function formatTime(moment: string | number | Date, timeZone: string): string {
  return new Intl.DateTimeFormat('en-US', {
    weekday: 'short',
    hour: 'numeric',
    minute: '2-digit',
    timeZone,
    timeZoneName: 'short',
  })
    .format(new Date(moment))
    .replace(',', '');
}

/** For example ["2:40", "PM"], or ["2", "PM"] on the hour, for narrow labels. */
export function clockParts(moment: string, timeZone: string): [string, string] {
  const [time = '', period = ''] = new Intl.DateTimeFormat('en-US', {
    hour: 'numeric',
    minute: '2-digit',
    timeZone,
  })
    .format(new Date(moment))
    .split(/\s/);
  return [time.replace(':00', ''), period];
}

/** For example "Thu, Dec 31, 2:40 PM CST". */
export function formatDateTime(moment: string | number | Date, timeZone: string): string {
  return new Intl.DateTimeFormat('en-US', {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
    timeZone,
    timeZoneName: 'short',
  }).format(new Date(moment));
}

/** Wall-clock value for a datetime-local input, such as "2026-12-31T14:40". */
export function toLocalInput(moment: Date, timeZone: string): string {
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat('en-US', {
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      hourCycle: 'h23',
      timeZone,
    })
      .formatToParts(moment)
      .map((part) => [part.type, part.value]),
  );
  return `${parts.year}-${parts.month}-${parts.day}T${parts.hour}:${parts.minute}`;
}
