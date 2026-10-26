import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';

import { ErrorMessage } from '../../../shared/components/Pieces.jsx';
import { pairCamera } from '../services/proctoring.service.js';
import { Streaming } from '../components/Streaming.jsx';

/**
 * An extra room camera for one exam (spec §4.5, decision D1).
 *
 * Deliberately outside the signed-in app: this runs on a tablet propped at the back of a hall,
 * which has no SIS account and should not have one. The pairing code is the whole credential,
 * and it buys exactly one thing — the right to stream frames into one exam.
 *
 * So this page shows no roster, no names and no events. Whoever walks past the tablet learns
 * nothing about who is in the room or what has been flagged.
 */
export default function CameraStation() {
  const [code, setCode] = useState('');
  const [paired, setPaired] = useState(null);
  const [error, setError] = useState(null);

  const pair = useMutation({
    mutationFn: (value) => pairCamera(value),
    onSuccess: (data) => {
      setError(null);
      setPaired(data);
    },
    onError: setError,
  });

  if (paired) return <Streaming paired={paired} code={code} onStop={() => setPaired(null)} />;

  return (
    <main className="content narrow">
      <h1>Room camera</h1>
      <p className="meta">
        Enter the pairing code from the exam page. This device will send frames for that exam and
        nothing else — it cannot see the roster or the results.
      </p>
      <ErrorMessage error={error} />
      <form
        className="stack"
        aria-label="Pair this camera"
        onSubmit={(event) => {
          event.preventDefault();
          pair.mutate(code.trim().toUpperCase());
        }}
      >
        <label>
          Pairing code
          <input
            required
            aria-label="Pairing code"
            value={code}
            onChange={(event) => setCode(event.target.value)}
            autoComplete="off"
            autoCapitalize="characters"
          />
        </label>
        <button type="submit" className="primary" disabled={!code || pair.isPending}>
          {pair.isPending ? 'Pairing…' : 'Pair'}
        </button>
      </form>
    </main>
  );
}
