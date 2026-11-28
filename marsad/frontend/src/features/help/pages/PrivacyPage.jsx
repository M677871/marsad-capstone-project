import { PRIVACY } from '../content/privacy.jsx';

// Open to every signed-in role, like its footer link.
export default function Privacy() {
  return (
    <>
      <div className="page-intro">
        <h1>Privacy</h1>
        <p className="meta">What Marsad keeps, what it throws away, and who can see what.</p>
      </div>
      {PRIVACY.body}
    </>
  );
}
