import { useEffect } from 'react';

// The tab icon is the Marsad mark by default (login page, platform admin). While a university
// user is signed in it shows their university's logo, and goes back to the Marsad mark when the
// header unmounts (sign-out).
export function useFavicon(href) {
  useEffect(() => {
    if (!href) return undefined;
    const link = document.querySelector('link[rel="icon"]');
    if (!link) return undefined;
    const previous = { href: link.getAttribute('href'), type: link.getAttribute('type') };
    link.setAttribute('href', href);
    link.removeAttribute('type');
    return () => {
      link.setAttribute('href', previous.href);
      if (previous.type) link.setAttribute('type', previous.type);
    };
  }, [href]);
}
