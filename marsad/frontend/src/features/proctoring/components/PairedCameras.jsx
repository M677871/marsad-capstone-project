import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import { useAuth } from '../../../shared/auth/context.js';
import { ErrorMessage, SectionLabel } from '../../../shared/ui/Pieces.jsx';
import { cameraCodesKey, issueCameraCode, useCameraCodes } from '../services/proctoring.service.js';

export function PairedCameras({ examId }) {
  const { request } = useAuth();
  const queryClient = useQueryClient();
  const [issued, setIssued] = useState(null);
  const [label, setLabel] = useState('');

  const codes = useCameraCodes(examId);

  const issue = useMutation({
    mutationFn: () => issueCameraCode(request, examId, label),
    onSuccess: (data) => {
      setIssued(data);
      setLabel('');
      queryClient.invalidateQueries({ queryKey: cameraCodesKey(examId) });
    },
  });

  return (
    <section aria-label="Room cameras">
      <SectionLabel>Extra room cameras</SectionLabel>
      <form
        className="stack"
        aria-label="Pair a camera"
        onSubmit={(event) => {
          event.preventDefault();
          issue.mutate();
        }}
      >
        <label>
          Where is it?
          <input
            required
            aria-label="Camera label"
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            placeholder="Back of hall"
          />
        </label>
        <button type="submit" className="primary" disabled={!label || issue.isPending}>
          {issue.isPending ? 'Getting a code…' : 'Get a pairing code'}
        </button>
      </form>
      <ErrorMessage error={issue.error ?? codes.error} />

      {issued && (
        <p className="success" role="status">
          Open <strong>/camera</strong> on the other device and enter <code>{issued.code}</code>.
          This is the only time the code is shown.
        </p>
      )}
      {(codes.data ?? []).length > 0 && (
        <p className="meta">
          {codes.data.length} camera code{codes.data.length === 1 ? '' : 's'} active:{' '}
          {codes.data.map((c) => c.label).join(', ')}.
        </p>
      )}
    </section>
  );
}
