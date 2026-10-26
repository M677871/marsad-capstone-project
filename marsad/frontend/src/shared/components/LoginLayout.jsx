import { Footer } from './Footer.jsx';
import { ThemeToggle } from './ThemeToggle.jsx';

/**
 * The frame both sign-in pages share: the Mrsad logo above centred content, a theme switch in
 * the corner, and the spec's footer (§7) at the bottom.
 *
 * `admin` keeps the Platform Admin surface visibly distinct from the university-facing app
 * (different role, different scope), exactly as the admin console does.
 */
export function LoginLayout({ children, admin = false }) {
  return (
    <div className={`shell login${admin ? ' admin' : ''}`}>
      <ThemeToggle className="login-theme" />
      <main className="login-main">
        <img
          className="login-logo"
          src={`${import.meta.env.BASE_URL}images/logo.png`}
          alt="Mrsad"
          width="180"
          height="89"
        />
        {children}
      </main>
      <Footer plain />
    </div>
  );
}
