import { useCallback, useState } from 'react';

export function useChartWidth(fallback) {
  const [width, setWidth] = useState(fallback);
  const ref = useCallback((node) => {
    if (!node || typeof ResizeObserver === 'undefined') return undefined;
    const observer = new ResizeObserver(([entry]) => {
      setWidth(Math.max(180, Math.round(entry.contentRect.width)));
    });
    observer.observe(node);
    return () => observer.disconnect();
  }, []);
  return [ref, width];
}
