import { useCallback, useLayoutEffect, useState } from 'react';

const KEY = 'mrsad.theme';

function initialTheme() {
  try {
    const stored = localStorage.getItem(KEY);
    if (stored === 'light' || stored === 'dark') return stored;
  } catch {
    // Storage can be unavailable (private mode); fall back to the OS preference.
  }
  return globalThis.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}

/** Light/dark preference, applied as data-theme on <html> and remembered per browser. */
export function useTheme() {
  const [theme, setTheme] = useState(initialTheme);

  // A layout effect, not a plain one: it runs before the browser paints, so the login page in dark
  // mode does not flash light first.
  useLayoutEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      localStorage.setItem(KEY, theme);
    } catch {
      // Not being able to remember the choice is not worth failing over.
    }
  }, [theme]);

  const toggle = useCallback(() => setTheme((t) => (t === 'dark' ? 'light' : 'dark')), []);
  return { theme, toggle };
}
