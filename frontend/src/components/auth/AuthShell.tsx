import type { ReactNode } from 'react';
import { Play } from 'lucide-react';
import { AuthArtwork } from './AuthArtwork';
import { SignInIcon } from './SignInIcon';
import '../../styles/auth-experience.css';

export function AuthShell({ children, stage, onReplayIntro }: { children: ReactNode; stage: string; onReplayIntro?: () => void }) {
  return (
    <div className="auth-experience">
      <AuthArtwork />
      <a className="skip-link" href="#auth-main">Skip to form</a>
      <div className="auth-frame">
        <header className="auth-masthead">
          <div className="auth-wordmark">
            <span className="auth-logo" aria-hidden="true"><i /></span><span>Nova<span>Bank</span></span>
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
          {onReplayIntro && <button type="button" className="nova-intro-replay" onClick={onReplayIntro}><Play size={14} aria-hidden="true" /> Replay introduction</button>}
        </footer>
      </div>
    </div>
  );
}
