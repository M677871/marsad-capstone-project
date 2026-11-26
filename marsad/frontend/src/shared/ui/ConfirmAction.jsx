import { useId } from 'react';

import { Modal } from './Modal.jsx';

export function ConfirmAction({ title, children, action, onConfirm, onCancel }) {
  const id = useId();
  return (
    <Modal titleId={id} descriptionId={`${id}-description`} onDismiss={onCancel}>
      <h2 id={id}>{title}</h2>
      <p id={`${id}-description`}>{children}</p>
      <div className="modal-actions">
        <button type="button" onClick={onCancel}>Cancel</button>
        <button type="button" className="danger-outline" onClick={onConfirm}>{action}</button>
      </div>
    </Modal>
  );
}
