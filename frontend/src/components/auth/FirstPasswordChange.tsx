import { useState, type FormEvent } from 'react';
import { request } from '../../api';
import { AuthBack, AuthSubmit } from './AuthUi';

export function FirstPasswordChange({ token, finished }: { token: string; finished: (changed: boolean) => void }) {
  const [challenge, setChallenge] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const headers = { Authorization: `Bearer ${token}` };

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const form = event.currentTarget;
    const fields = new FormData(form);
    setBusy(true); setError('');
    try {
      if (challenge) {
        await request('/actions/confirm', undefined, { method: 'POST',
          headers: { ...headers, 'Idempotency-Key': crypto.randomUUID() },
          body: JSON.stringify({ challenge_id: challenge, code: fields.get('code') }) });
        finished(true);
      } else {
        const draft = await request<{ challenge_id: string }>('/customer/profile/change', undefined, {
          method: 'POST', headers,
          body: JSON.stringify({ field: 'password', password: fields.get('current'), value: fields.get('replacement') }) });
        form.reset(); setChallenge(draft.challenge_id);
      }
    } catch (err) { setError((err as Error).message); }
    finally { setBusy(false); }
  }

  async function signOut() {
    setBusy(true);
    try { await request('/auth/logout', undefined, { method: 'POST', headers }); }
    finally { finished(false); }
  }

  return <form className="auth-form" onSubmit={submit} aria-busy={busy}>
    <AuthBack onClick={() => void signOut()} disabled={busy} />
    <h1>{challenge ? 'Confirm your password change' : 'Replace your generated administrator password'}</h1>
    {challenge ? <label>Confirmation code from the local operator inbox
      <input name="code" required autoComplete="one-time-code" inputMode="numeric" pattern="[0-9]{6}" maxLength={6} />
    </label> : <>
      <label>Current generated password<input type="password" name="current" required autoComplete="current-password" /></label>
      <label>New password (15 to 128 characters)<input type="password" name="replacement" required
        minLength={15} maxLength={128} autoComplete="new-password" /></label>
    </>}
    {error && <p className="form-error" role="alert">{error}</p>}
    <AuthSubmit busy={busy}>{challenge ? 'Confirm password change' : 'Request confirmation'}</AuthSubmit>
  </form>;
}
