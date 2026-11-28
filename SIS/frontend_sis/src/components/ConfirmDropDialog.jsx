import { useEffect, useId, useRef } from 'react';

import './ConfirmDropDialog.css';

export function ConfirmDropDialog({ studentName, fallbackFocusRef, onCancel, onConfirm }) {
  const id = useId();
  const dialogRef = useRef(null);
  const cancelRef = useRef(null);
  const confirmed = useRef(false);

  useEffect(() => {
    const dialog = dialogRef.current;
    const previousFocus = document.activeElement;
    const fallback = fallbackFocusRef.current;
    dialog.showModal();
    cancelRef.current.focus();
    return () => {
      dialog.close();
      const restoreTo = previousFocus?.isConnected && previousFocus !== document.body &&
        !previousFocus.matches(':disabled')
        ? previousFocus
        : fallback;
      restoreTo?.focus({ preventScroll: true });
    };
  }, [fallbackFocusRef]);

  function confirm() {
    if (confirmed.current) return;
    confirmed.current = true;
    onConfirm();
  }

  return (
    <dialog
      className="drop-dialog"
      ref={dialogRef}
      aria-labelledby={id}
      aria-describedby={`${id}-message`}
      onCancel={(event) => {
        event.preventDefault();
        onCancel();
      }}
    >
      <div className="drop-dialog-heading">
        <h2 id={id}>Drop Student</h2>
        <button type="button" aria-label="Close" onClick={onCancel}>×</button>
      </div>
      <p id={`${id}-message`}>
        Are you sure you want to drop this student?
        <br />{' '}
        <strong>{studentName}</strong>
      </p>
      <div className="drop-dialog-actions">
        <button ref={cancelRef} type="button" onClick={onCancel}>No, Cancel</button>
        <button className="drop-confirm" type="button" onClick={confirm}>Yes, Drop Student</button>
      </div>
    </dialog>
  );
}
