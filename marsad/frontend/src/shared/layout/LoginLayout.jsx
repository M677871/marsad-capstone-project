import { Footer } from './Footer.jsx';
import { ThemeToggle } from './ThemeToggle.jsx';

export function LoginLayout({ children, admin = false }) {
  return (
    <div className={`shell login${admin ? ' admin' : ''}`}>
      <ThemeToggle className="login-theme" />
      <main className="login-main">
        <div className="login-card">
          <img
            className="login-logo"
            src={`${import.meta.env.BASE_URL}images/logo.png`}
            alt="Mrsad"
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
