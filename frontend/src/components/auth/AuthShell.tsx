import type { ReactNode } from 'react';
import { AuthArtwork } from './AuthArtwork';
import { SignInIcon } from './SignInIcon';
import '../../styles/auth-experience.css';

export function AuthShell({ children, stage }: { children: ReactNode; stage: string; }) {
  return (
    <div className="auth-experience">
      <AuthArtwork />
      <a className="skip-link" href="#auth-main">Skip to form</a>
      <div className="auth-frame">
        <header className="auth-masthead">
          <div className="auth-wordmark">
            <img className="auth-logo" src="/novabank.svg" width="40" height="40" alt="" />
            <span>Nova<span>Bank</span></span>
          </div>
          <span className="auth-demo-tag">Demo environment</span>
        </header>
        <main id="auth-main" className="auth-main" tabIndex={-1}>
          <div className={`auth-surface auth-surface-${stage}`}>
            <div className="auth-stage" key={stage}>{children}</div>
          </div>
        </main>
        <footer className="auth-page-footer">
          <p><SignInIcon name="shield" /> Use sample details only.</p>
        </footer>
      </div>
    </div>
  );
}
