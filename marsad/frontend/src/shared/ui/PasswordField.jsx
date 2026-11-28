import { useId, useState } from 'react';

import { Icon } from './Icon.jsx';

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
          <Icon name={visible ? 'eye-off' : 'eye'} size={20} />
        </button>
      </div>
    </div>
  );
}
