import { useEffect, useRef } from 'react';

export function Modal({ titleId, descriptionId, onDismiss, initialFocusRef, className = '', children }) {
  const ref = useRef(null);

  useEffect(() => {
    const dialog = ref.current;
    const previousFocus = document.activeElement;
    const page = dialog.closest('main[tabindex="-1"]');
    dialog.showModal();
    initialFocusRef?.current?.focus();
    return () => {
      dialog.close();
      const restoreTo = previousFocus?.isConnected && previousFocus !== document.body &&
        !previousFocus.matches(':disabled')
        ? previousFocus
        : page;
      restoreTo?.focus({ preventScroll: true });
    };
  }, [initialFocusRef]);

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
