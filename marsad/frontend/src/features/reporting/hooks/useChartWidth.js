import { useCallback, useState } from 'react';

/**
 * The chart's real width in pixels, so it is drawn 1:1 and its text keeps its size in a narrow
 * card. Without ResizeObserver (tests, old browsers) it keeps the fallback and scales instead.
 */
export function useChartWidth(fallback) {
  const [width, setWidth] = useState(fallback);
  const ref = useCallback((node) => {
    if (!node || typeof ResizeObserver === 'undefined') return undefined;
    const observer = new ResizeObserver(([entry]) => {
      setWidth(Math.max(280, Math.round(entry.contentRect.width)));
    });
    observer.observe(node);
    return () => observer.disconnect();
  }, []);
  return [ref, width];
}
