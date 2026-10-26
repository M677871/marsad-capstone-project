import { useCallback, useEffect, useState } from 'react';

// Loads data for the current `key` (e.g. a URL). Changing the key or calling reload() refetches.
// State is keyed so stale results from a previous key are never shown as current.
export function useLoad(load, key) {
  const [version, setVersion] = useState(0);
  const [result, setResult] = useState({ requestKey: null, data: undefined, error: null });
  const requestKey = key === null ? null : `${key}#${version}`;

  useEffect(() => {
    if (requestKey === null) return undefined;
    let active = true;
    load()
      .then((data) => active && setResult({ requestKey, data, error: null }))
      .catch((error) => active && setResult({ requestKey, data: undefined, error }));
    return () => {
      active = false;
    };
    // `load` is expected to change whenever `key` does; requestKey captures both.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [requestKey]);

  const reload = useCallback(() => setVersion((v) => v + 1), []);
  const current = result.requestKey === requestKey;
  return {
    data: current ? result.data : undefined,
    error: current ? result.error : null,
    loading: requestKey !== null && !current,
    reload,
  };
}
