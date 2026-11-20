// How schedule times are said on the attendance page.

function duration(minutes) {
  if (minutes < 60) return `${minutes} min`;
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  return rest === 0 ? `${hours} h` : `${hours} h ${rest} min`;
}

/** "in 55 min" from the server's clock (`now`), or null when either moment is missing. */
export function startsIn(startsAt, now) {
  if (!startsAt || !now) return null;
  const minutes = Math.ceil((Date.parse(startsAt) - Date.parse(now)) / 60_000);
  if (Number.isNaN(minutes)) return null;
  return minutes <= 0 ? 'starting now' : `in ${duration(minutes)}`;
}

/** "Sat 26 Sep" for a calendar date (YYYY-MM-DD), never shifted by the browser's timezone. */
export function calendarDay(isoDate) {
  if (!isoDate) return '—';
  const parsed = new Date(`${isoDate}T00:00:00Z`);
  if (Number.isNaN(parsed.getTime())) return isoDate;
  return parsed.toLocaleDateString(undefined, {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
    timeZone: 'UTC',
  });
}

/** Today in the browser's own calendar, as the date input wants it. */
export function localToday() {
  const now = new Date();
  const pad = (n) => String(n).padStart(2, '0');
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}
