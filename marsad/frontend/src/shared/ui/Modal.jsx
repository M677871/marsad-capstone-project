import { useEffect, useRef } from 'react';

export function Modal({ titleId, descriptionId, onDismiss, className = '', children }) {
  const ref = useRef(null);

  useEffect(() => {
    const dialog = ref.current;
    const previousFocus = document.activeElement;
    const page = dialog.closest('main[tabindex="-1"]');
    dialog.showModal();
    return () => {
      dialog.close();
      const restoreTo = previousFocus?.isConnected && previousFocus !== document.body
        ? previousFocus
        : page;
      restoreTo?.focus({ preventScroll: true });
    };
  }, []);

  return (
    <dialog
      ref={ref}
      className={`modal ${className}`.trim()}
      aria-labelledby={titleId}
      aria-describedby={descriptionId}
      onCancel={(event) => {
        event.preventDefault();
        onDismiss();
      }}
    >
      {children}
    </dialog>
  );
}
