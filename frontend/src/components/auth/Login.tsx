import { useState, type FormEvent, type Ref } from 'react';
import { AuthHeading, AuthSubmit } from './AuthUi';
import { SignInIcon } from './SignInIcon';

interface LoginProps {
  onLogin: (username: string, password: string) => Promise<void>;
  notice: string | null;
  success?: string | null;
  headingRef?: Ref<HTMLHeadingElement>;
  onNavigate?: (mode: 'register' | 'forgot' | 'resend') => void;
}

export function Login({ onLogin, notice, success, headingRef, onNavigate }: LoginProps) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [reveal, setReveal] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy || !username.trim() || !password) return;

    setBusy(true);
    setError(null);
    try {
      await onLogin(username.trim(), password);
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }

  return (
    <form className="auth-form auth-form-login" onSubmit={submit} aria-label="Sign in" aria-busy={busy}>
      <AuthHeading headingRef={headingRef} mark={<SignInIcon name="shield" />} title="Sign in"
        subtitle="Enter your NovaBank account details." />
      {success && <div className="auth-success" role="status">{success}</div>}
      {(error || notice) && <div className="form-error" role="alert">{error || notice}</div>}
      <div className="auth-fields">
        <div className="auth-field">
          <label htmlFor="signin-username">Username</label>
          <div className="signin-input">
            <SignInIcon name="account" />
            <input id="signin-username" name="username" autoComplete="username" autoCapitalize="none" spellCheck={false}
              value={username} onChange={e => setUsername(e.target.value)} placeholder="Enter your username" required readOnly={busy} />
          </div>
        </div>
        <div className="auth-field">
          <div className="auth-field-heading">
            <label htmlFor="signin-password">Password</label>
            <button className="auth-text-button" type="button" disabled={busy || !onNavigate}
              onClick={() => onNavigate?.('forgot')}>Forgot password?</button>
          </div>
          <div className="auth-password signin-input">
            <SignInIcon name="password" />
            <input id="signin-password" name="password" type={reveal ? 'text' : 'password'} autoComplete="current-password"
              value={password} onChange={e => setPassword(e.target.value)} placeholder="Enter your password" required readOnly={busy} />
            <button type="button" className="auth-reveal" aria-label={reveal ? 'Hide password' : 'Show password'}
              onClick={() => setReveal(!reveal)}>
              <SignInIcon name={reveal ? 'hidden' : 'visible'} />
            </button>
          </div>
        </div>
      </div>
      <AuthSubmit busy={busy} busyText="Signing in…" disabled={!username.trim() || !password}>Sign in</AuthSubmit>
      <div className="auth-login-actions">
        <button className="auth-text-button" type="button" disabled={busy || !onNavigate}
          onClick={() => onNavigate?.('register')}><SignInIcon name="add-user" /> Create an account</button>
        <button className="auth-text-button" type="button" disabled={busy || !onNavigate}
          onClick={() => onNavigate?.('resend')}><SignInIcon name="mail" /> Verify your email</button>
      </div>
    </form>
  );
}
