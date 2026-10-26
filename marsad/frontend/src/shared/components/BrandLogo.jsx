import { useState } from 'react';

/**
 * The university's logo, as the SIS supplies it.
 *
 * Logos arrive as arbitrary files, and many are opaque images on a white ground. That is
 * invisible on a light header but shows up as a white tile on a dark one. What fixes it depends
 * on the shape, so the shape is read once the image has loaded:
 *
 *  - square (an emblem or badge): clipped to a circle, which removes the white corners
 *    cleanly in both themes;
 *  - anything else (a wordmark): left unclipped, and given a small light plate in dark mode
 *    so it reads as a deliberate badge rather than a mistake.
 *
 * The decision is applied in CSS through the class this sets. The file itself is never altered.
 */
export function BrandLogo({ src, alt }) {
  const [shape, setShape] = useState(null);

  function classify(image) {
    if (!image.naturalWidth || !image.naturalHeight) return;
    const ratio = image.naturalWidth / image.naturalHeight;
    setShape(Math.abs(ratio - 1) <= 0.08 ? 'round' : 'wide');
  }

  return (
    <img
      src={src}
      alt={alt}
      className={shape ? `logo-${shape}` : undefined}
      onLoad={(event) => classify(event.currentTarget)}
    />
  );
}
