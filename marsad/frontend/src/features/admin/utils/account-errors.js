// An API route this page relies on that the server does not have answers 404 "Not Found": the
// API is an older version than this page (in development: it was started before an update and
// has not been restarted). Say that, instead of a bare "Not Found".
export function accountsUnavailable(error) {
  if (error?.status !== 404) return error;
  return {
    message:
      'Account settings are not available from this Marsad API: it is an older version than this page. Restart the Marsad API (in development: bash stop.sh, then bash start.sh), then reload.',
  };
}
