import { useState } from 'react';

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
