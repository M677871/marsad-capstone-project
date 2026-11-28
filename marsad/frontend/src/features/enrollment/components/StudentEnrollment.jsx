import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useState } from 'react';

import { useAuth } from '../../../shared/auth/context.js';
import { ConfirmAction } from '../../../shared/ui/ConfirmAction.jsx';
import { ErrorMessage, SectionLabel, StatusPill } from '../../../shared/ui/Pieces.jsx';
import { useCamera } from '../../../shared/hooks/useCamera.js';
import {
  STUDENTS_KEY,
  deleteFaces,
  enrollFaces,
  verifyFace,
} from '../services/enrollment.service.js';
import { DuplicateNotice } from './DuplicateNotice.jsx';
import { VerificationResult } from './VerificationResult.jsx';

const MIN_PHOTOS = 3;
const MAX_PHOTOS = 5;

const DUPLICATE_CODES = new Set(['duplicate_face', 'possible_duplicate_face']);

export function StudentEnrollment({ row }) {
  const { request } = useAuth();
  const queryClient = useQueryClient();
  const [shots, setShots] = useState([]);
  const [error, setError] = useState(null);
  const [result, setResult] = useState(null);
  const [verification, setVerification] = useState(null);
  const [confirmRemoval, setConfirmRemoval] = useState(false);
  const { videoRef, state: cameraState, error: cameraError, start, stop, capture } = useCamera();

  const student = row.student;
  const enrolled = row.photo_count > 0;

  const discardShots = useCallback(() => {
    setShots((current) => {
      current.forEach((shot) => URL.revokeObjectURL(shot.url));
      return [];
    });
  }, []);

  useEffect(() => discardShots, [discardShots]);

  const refreshStudents = () => queryClient.invalidateQueries({ queryKey: STUDENTS_KEY });

  const enroll = useMutation({
    mutationFn: (answers) =>
      enrollFaces(request, student.id, shots.map((shot) => shot.blob), answers),
    onSuccess: (data) => {
      setResult(data);
      setError(null);
      discardShots();
      refreshStudents();
    },
    onError: (cause) => {
      setResult(null);
      setError(cause);
    },
  });

  const verify = useMutation({
    mutationFn: async () => {
      const blob = await capture();
      if (!blob) throw new Error('The camera is not running.');
      return verifyFace(request, student.id, blob);
    },
    onSuccess: (data) => {
      setVerification(data);
      setError(null);
    },
    onError: (cause) => {
      setVerification(null);
      setError(cause);
    },
  });

  const remove = useMutation({
    mutationFn: () => deleteFaces(request, student.id),
    onSuccess: () => {
      setResult(null);
      setVerification(null);
      setError(null);
      refreshStudents();
    },
    onError: setError,
  });

  const takeShot = async () => {
    const blob = await capture();
    if (!blob) return;
    setShots((current) =>
      current.length >= MAX_PHOTOS
        ? current
        : [...current, { id: crypto.randomUUID(), blob, url: URL.createObjectURL(blob) }],
    );
  };

  const addFiles = (event) => {
    const files = [...event.target.files].slice(0, MAX_PHOTOS - shots.length);
    setShots((current) => [
      ...current,
      ...files.map((file) => ({
        id: crypto.randomUUID(),
        blob: file,
        url: URL.createObjectURL(file),
      })),
    ]);
    event.target.value = '';
  };

  const dropShot = (id) =>
    setShots((current) => {
      const going = current.find((shot) => shot.id === id);
      if (going) URL.revokeObjectURL(going.url);
      return current.filter((shot) => shot.id !== id);
    });

  const photoProblems = error?.details?.photos ?? [];
  const live = cameraState === 'live';

  return (
    <>
      <div className="row">
        <StatusPill tone={enrolled ? 'success' : 'neutral'}>
          {enrolled ? `${row.photo_count} photos enrolled` : 'not enrolled'}
        </StatusPill>
        {enrolled && !row.matches_current_model && (
          <span className="meta">
            Enrolled with a different model — re-enroll before this student can be recognised.
          </span>
        )}
        {enrolled && (
          <button type="button" className="danger-outline" onClick={() => setConfirmRemoval(true)} disabled={remove.isPending}>
            Delete enrollment
          </button>
        )}
      </div>

      <SectionLabel>Capture</SectionLabel>
      <div className="camera">
        <video ref={videoRef} playsInline muted aria-label="Camera preview" />
        <div className="row">
          {live ? (
            <>
              <button
                type="button"
                className="primary"
                onClick={takeShot}
                disabled={shots.length >= MAX_PHOTOS}
              >
                Take photo ({shots.length}/{MAX_PHOTOS})
              </button>
              <button type="button" onClick={stop}>
                Stop camera
              </button>
            </>
          ) : (
            <button type="button" className="primary" onClick={start}>
              Start camera
            </button>
          )}
          <label className="file-input">
            Use existing photos
            <input type="file" accept="image/*" multiple onChange={addFiles} />
          </label>
        </div>
        {cameraError && (
          <p role="alert" className="error">
            {cameraError}
          </p>
        )}
      </div>

      {shots.length > 0 && (
        <ul className="thumbnails">
          {shots.map((shot, index) => (
            <li key={shot.id}>
              <img src={shot.url} alt={`Capture ${index + 1}`} />
              <button type="button" onClick={() => dropShot(shot.id)}>
                Remove
              </button>
            </li>
          ))}
        </ul>
      )}

      {DUPLICATE_CODES.has(error?.code) ? (
        <DuplicateNotice
          error={error}
          pending={enroll.isPending}
          onUseDifferentPhoto={() => {
            discardShots();
            setError(null);
          }}
          onCancel={() => setError(null)}
          onConfirmPossibleMatch={() => enroll.mutate({ confirmPossibleMatch: true })}
          onConfirmDistinct={(ids, reason) =>
            enroll.mutate({ confirmDistinctFrom: ids, distinctReason: reason })
          }
        />
      ) : (
        <ErrorMessage error={error} />
      )}
      {photoProblems.length > 0 && (
        <ul className="error">
          {photoProblems.map((problem) => (
            <li key={problem.index}>
              Photo {problem.index + 1}: {problem.message}
            </li>
          ))}
        </ul>
      )}

      <div className="row">
        <button
          type="button"
          className="primary"
          onClick={() => enroll.mutate()}
          disabled={shots.length < MIN_PHOTOS || enroll.isPending}
        >
          {enroll.isPending ? 'Enrolling…' : `Enroll ${student.name}`}
        </button>
        {shots.length < MIN_PHOTOS && (
          <span className="meta">At least {MIN_PHOTOS} photos are needed.</span>
        )}
      </div>

      {result && (
        <p className="success" role="status">
          Enrolled from {result.photos_accepted} photos. The photos themselves were discarded.
        </p>
      )}

      {enrolled && (
        <>
          <SectionLabel>Check it works</SectionLabel>
          <p className="meta">
            Take one more photo. It is matched against every enrolled student, so it will say if
            the capture looks more like somebody else.
          </p>
          <div className="row">
            <button type="button" onClick={() => verify.mutate()} disabled={!live || verify.isPending}>
              {verify.isPending ? 'Checking…' : 'Capture and check'}
            </button>
            {!live && <span className="meta">Start the camera first.</span>}
          </div>
          {verification && <VerificationResult verification={verification} student={student} />}
        </>
      )}
      {confirmRemoval && (
        <ConfirmAction
          title={`Delete enrollment for ${student.name}?`}
          action="Delete enrollment"
          onCancel={() => setConfirmRemoval(false)}
          onConfirm={() => {
            remove.mutate();
            setConfirmRemoval(false);
          }}
        >
          Marsad will need a new enrollment before it can recognize this student again.
        </ConfirmAction>
      )}
    </>
  );
}
