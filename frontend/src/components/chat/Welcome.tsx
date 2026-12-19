import { ArrowUpRight, FileText, KeyRound, ShieldCheck, Sparkles, UserCheck } from 'lucide-react';

import type { DemoUser, DocumentReference } from '../../types';

import { suggestions } from './suggestions';

interface WelcomeProps {
  user: DemoUser | null;
  busy: boolean;
  pickSuggestion: (text: string) => void;
  selectedFile?: DocumentReference | null;
}

const PROMISES = [
  { icon: <KeyRound size={15} aria-hidden="true" />, text: 'Never asks for your OTP, PIN or password' },
  { icon: <UserCheck size={15} aria-hidden="true" />, text: 'Payments are drafts until you approve' },
  { icon: <ShieldCheck size={15} aria-hidden="true" />, text: 'Every action is permission-checked' },
];

export function Welcome({ user, busy, pickSuggestion, selectedFile }: WelcomeProps) {
  if (selectedFile) return <div className="welcome">
    <section className="welcome-hero"><span className="assistant-avatar assistant-avatar-lg" aria-hidden="true"><FileText size={28} /></span><div><h1>Let's read your document</h1><p className="preserve-lines">{selectedFile.name}</p></div></section>
    <p className="trace-note">Ask naturally. This file stays selected for follow-up questions in this conversation. Remove it above the message box to return to banking questions.</p>
    <h2 className="welcome-label">Try asking about this file</h2>
    <div className="suggestion-list">{[['Summarize','Summarize this document.'],['Key points','What are the main topics in this document?'],['Action items','What action items are listed?']].map(([title,text])=><button key={title} className="suggestion" disabled={busy} onClick={()=>pickSuggestion(text)}><span className="suggestion-icon"><FileText size={18} aria-hidden="true" /></span><span className="suggestion-text"><strong>{title}</strong><q>{text}</q></span><ArrowUpRight size={17} aria-hidden="true" /></button>)}</div>
  </div>;
  return (
    <div className="welcome">
      <section className="welcome-hero">
        <span className="assistant-avatar assistant-avatar-lg" aria-hidden="true"><Sparkles size={28} /></span>
        <div>
          <h1>Hi{user ? ` ${user.name.split(' ')[0]}` : ''}, how can I help?</h1>
          <p>Check your accounts, prepare a transfer or ask a question about an uploaded document.</p>
        </div>
      </section>
      <ul className="welcome-promises">
        {PROMISES.map(p => <li key={p.text}>{p.icon}<span>{p.text}</span></li>)}
      </ul>
      <h2 className="welcome-label">Try asking</h2>
      <div className="suggestion-list">
        {suggestions.map(s => (
          <button key={s.title} className={`suggestion tone-${s.tone}`} disabled={!user || busy} onClick={() => pickSuggestion(s.text)}>
            <span className="suggestion-icon">{s.icon}</span>
            <span className="suggestion-text"><strong>{s.title}</strong><small>{s.detail}</small><q>{s.text}</q></span>
            <ArrowUpRight className="suggestion-go" size={18} aria-hidden="true" />
          </button>
        ))}
      </div>
    </div>
  );
}
