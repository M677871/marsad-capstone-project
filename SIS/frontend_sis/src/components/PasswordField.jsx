import { useId, useState } from 'react';

import './PasswordField.css';

export function PasswordField({ label, ...inputProps }) {
  const id = useId();
  const [visible, setVisible] = useState(false);

  return (
    <div className="password-field">
      <label htmlFor={id}>{label}</label>
      <div className="password-control">
        <input {...inputProps} id={id} type={visible ? 'text' : 'password'} spellCheck={false} autoCapitalize="none" />
        <button
          type="button"
          aria-controls={id}
          aria-label={visible ? 'Hide password' : 'Show password'}
          onClick={() => setVisible((shown) => !shown)}
        >
          <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor"
            strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
            {visible ? (
              <>
                <path d="M3 3l18 18M10.6 6.1A12 12 0 0 1 12 6c6.4 0 10 6 10 6a16 16 0 0 1-2.7 3.1M6.4 7.8A16 16 0 0 0 2 12s3.6 6 10 6c1.8 0 3.4-.5 4.8-1.2" />
                <path d="M10.2 10.2a2.5 2.5 0 0 0 3.6 3.6" />
              </>
            ) : (
              <>
                <path d="M2 12s3.6-6 10-6 10 6 10 6-3.6 6-10 6-10-6-10-6Z" />
                <circle cx="12" cy="12" r="2.5" />
              </>
            )}
          </svg>
        </button>
      </div>
    </div>
  );
}
