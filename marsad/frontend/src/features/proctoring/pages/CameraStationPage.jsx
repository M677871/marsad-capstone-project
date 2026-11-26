import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';

import { Card, ErrorMessage } from '../../../shared/ui/Pieces.jsx';
import { pairCamera } from '../services/proctoring.service.js';
import { Streaming } from '../components/Streaming.jsx';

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
      <div className="page-intro">
        <h1>Room camera</h1>
        <p className="meta">
          Enter the pairing code shown on the exam page to connect this camera. This device can
          send frames for that exam and cannot see the roster or the results.
        </p>
      </div>
      <Card>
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
              spellCheck={false}
            />
          </label>
          <button type="submit" className="primary" disabled={!code || pair.isPending} aria-busy={pair.isPending}>
            {pair.isPending ? 'Pairing…' : 'Pair'}
          </button>
        </form>
      </Card>
    </main>
  );
}
