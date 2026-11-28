import { Footer } from './Footer.jsx';
import { ThemeToggle } from './ThemeToggle.jsx';

// The sign-in page: one open column (the logo, the title, the form) on a plain white or black
// page with a faint square grid behind it. No card, no side panel.
export function LoginLayout({ children, admin = false }) {
  return (
    <div className={`shell login${admin ? ' admin' : ''}`}>
      <ThemeToggle className="login-theme" />
      <main className="login-main">
        <div className="login-card">
          <img
            className="login-logo"
            src={`${import.meta.env.BASE_URL}images/logo.png`}
            alt="Marsad"
            width="220"
            height="105"
          />
          {children}
        </div>
      </main>
      <Footer plain />
    </div>
  );
}
