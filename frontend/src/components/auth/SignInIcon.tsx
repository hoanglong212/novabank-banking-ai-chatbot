type SignInIconName = 'account' | 'password' | 'visible' | 'hidden' | 'shield' | 'mail' | 'add-user';

export function SignInIcon({ name }: { name: SignInIconName }) {
  return (
    <svg className="signin-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round">
      {name === 'account' && <>
        <circle className="signin-icon-tint" cx="12" cy="8" r="3.2" />
        <path d="M5.5 19.5v-1.2a4 4 0 0 1 4-4h5a4 4 0 0 1 4 4v1.2" />
      </>}
      {name === 'password' && <>
        <path d="M8.4 10V7.6a3.6 3.6 0 1 1 7.2 0V10" />
        <rect className="signin-icon-tint" x="5.7" y="10" width="12.6" height="10.2" rx="2.75" />
        <path d="M12 14v2.4" />
      </>}
      {(name === 'visible' || name === 'hidden') && <>
        <path d="M2.9 12s3.3-5.2 9.1-5.2 9.1 5.2 9.1 5.2-3.3 5.2-9.1 5.2S2.9 12 2.9 12Z" />
        <circle className="signin-icon-tint" cx="12" cy="12" r="2.2" />
        {name === 'hidden' && <><path className="signin-icon-cut" d="m4.1 19.9 15.8-15.8" /><path d="m4.1 19.9 15.8-15.8" /></>}
      </>}
      {name === 'shield' && <>
        <path className="signin-icon-tint" d="M12 2.8 4.8 5.6v5.6c0 4.2 2.7 7.5 7.2 9.6 4.5-2.1 7.2-5.4 7.2-9.6V5.6L12 2.8Z" />
        <path d="m8.8 12 2.05 2.05 4.35-4.35" />
      </>}
      {name === 'mail' && <>
        <rect className="signin-icon-tint" x="3.5" y="5.5" width="17" height="13" rx="3" />
        <path d="m5 7.5 5.3 4.35a2.7 2.7 0 0 0 3.4 0L19 7.5" />
      </>}
      {name === 'add-user' && <>
        <circle className="signin-icon-tint" cx="9" cy="7.8" r="3.1" />
        <path d="M3.5 19v-1.1a4 4 0 0 1 4-4h3a4 4 0 0 1 4 4V19M18 8v6m-3-3h6" />
      </>}
    </svg>
  );
}
