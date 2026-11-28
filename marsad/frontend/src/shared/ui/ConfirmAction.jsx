import { useId, useRef } from 'react';

import { Icon } from './Icon.jsx';
import { Modal } from './Modal.jsx';

export function ConfirmAction({ title, children, action, cancelAction = 'Cancel', closeLabel, onConfirm, onCancel }) {
  const id = useId();
  const cancelRef = useRef(null);
  const confirmed = useRef(false);

  function confirm() {
    if (confirmed.current) return;
    confirmed.current = true;
    onConfirm();
  }

  return (
    <Modal titleId={id} descriptionId={`${id}-description`} onDismiss={onCancel} initialFocusRef={cancelRef}>
      {closeLabel ? (
        <div className="modal-heading">
          <h2 id={id}>{title}</h2>
          <button type="button" aria-label={closeLabel} onClick={onCancel}>
            <Icon name="close" />
          </button>
        </div>
      ) : (
        <h2 id={id}>{title}</h2>
      )}
      <p id={`${id}-description`}>{children}</p>
      <div className="modal-actions">
        <button ref={cancelRef} type="button" onClick={onCancel}>{cancelAction}</button>
        <button type="button" className="danger-outline" onClick={confirm}>{action}</button>
      </div>
    </Modal>
  );
}
