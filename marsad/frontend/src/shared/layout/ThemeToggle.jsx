import { useTheme } from '../hooks/useTheme.js';

// Feather-style line icons, drawn as SVG so they centre exactly instead of depending on the
// metrics of whichever font happens to supply a sun or moon glyph.
const SUN = (
  <>
    <circle cx="12" cy="12" r="4" />
    <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41" />
  </>
);
const MOON = <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />;

/**
 * Light/dark switch. It shows the mode you would switch TO: a sun while dark, a moon while
 * light. Used on the pages that have no user menu yet (sign-in) and in the header.
 *
 * It is a control, not a login entry point: spec 4.1.2's "exactly two buttons" is about how
 * people can sign in, and this does not add a third way.
 */
export function ThemeToggle({ className = '' }) {
  const { theme, toggle } = useTheme();
  return (
    <button
      type="button"
      className={`theme-toggle ${className}`.trim()}
      onClick={toggle}
      aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`}
    >
      <svg
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
        focusable="false"
      >
        {theme === 'dark' ? SUN : MOON}
      </svg>
    </button>
  );
}
