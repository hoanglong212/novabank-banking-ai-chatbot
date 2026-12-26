import { useEffect, useRef, useState, type FormEvent } from 'react';
import { CheckCircle2, Clock3, KeyRound, TriangleAlert } from 'lucide-react';
import { PinForm } from '../profile/TransactionPin';

import { api, newKey, request } from '../../api';
import type { Bank, DemoUser, Transfer, TransferStart } from '../../types';
import { vnd } from '../../format';
import { BankPicker } from '../qr/BankPicker';
import { Sheet } from '../ui/Sheet';
import { ReceiptButton } from '../activity/ReceiptButton';
import { TransferStepUpGate } from './TransferStepUp';
import { TransferOverview } from './TransferOverview';
import { openInbox } from '../dev/Outbox';

const NOVABANK: Bank = { bin: 'NovaBank', code: 'NOVA', shortName: 'NovaBank', name: 'Internal transfer · instant', logo: '' };
const AMOUNTS = [50000, 100000, 200000, 500000];
const ERRORS: Record<string, string> = {
  INSUFFICIENT_FUNDS: 'Your balance is lower than this amount.',
  RECIPIENT_NOT_FOUND: 'No NovaBank account has this ID.',
  SAME_ACCOUNT: 'You cannot transfer to the same account.',
  UNKNOWN_BANK: 'This bank is not supported.',
  INVALID_ACCOUNT: 'Other banks use numeric account numbers.',
  ACCOUNT_NOT_OWNED: 'You can only pay from your own account.',
  OTP_INVALID: 'Wrong code. Check it and try again.',
  PIN_REQUIRED: 'Create your transaction PIN before making transfers.',
  PIN_LOCKED: 'Too many wrong PINs. Try again in 15 minutes.',
  OTP_EXPIRED: 'The verification code has expired. Request a new email code if this draft is still open.',
  OTP_LOCKED: 'Too many wrong OTPs. This transfer was cancelled.',
  ALREADY_PROCESSED: 'This transfer was already completed or cancelled.',
  DAILY_LIMIT_EXCEEDED: 'This transfer exceeds your daily limit.',
  VELOCITY_LIMIT_EXCEEDED: 'Too many transfers in a short time. Wait 10 minutes and try again.',
  NEW_RECIPIENT_LIMIT_EXCEEDED: 'First transfers to a new recipient are limited to 10,000,000 VND.',
  RECIPIENT_COOLING_OFF: 'This new recipient needs a short waiting period. Return to the proposal to see when bank verification becomes available.',
  TRANSFER_NOT_FOUND: 'Transfer not found.',
  VIETQR_UNAVAILABLE: 'The bank list is unavailable. Try again shortly.',
  DRAFT_EXPIRED: 'This transfer draft has expired. Close this window and start a new transfer.',
  ACCOUNT_NOT_ACTIVE: 'A sending or receiving account is frozen or closed. This transfer was cancelled.',
  IDEMPOTENCY_CONFLICT: 'This confirmation key belongs to another transfer. Close this window and try again.',
  POSTING_FAILED: 'The transfer could not be recorded. Check your activity before starting a new transfer.',
  LEDGER_MISMATCH: 'The account needs a balance check. No transfer was made. Please contact support.',
};
const explain = (err: unknown) => ERRORS[(err as Error).message] ?? (err as Error).message;

interface TransferSheetProps {
  user: DemoUser;
  start: TransferStart | null;
  onClose: () => void;
  onDone: () => void;
  onOrigin?: (value: { draftId: string; conversationId: string }) => void;
  step?: string;
  onNavigate?: (id: string, step: string) => void;
}

// Sheet renders its children only while open, so every opening starts a fresh flow.
export function TransferSheet({ user, start, onClose, onDone, onOrigin, step, onNavigate }: TransferSheetProps) {
  return (
    <Sheet open={start !== null} onClose={() => { if (start) onClose(); }} title="Transfer money">
      {start && <TransferFlow key={(start.draftId ?? 'new') + (step ?? '')} user={user} start={start} onClose={onClose} onDone={onDone}
        onOrigin={onOrigin} step={step} onNavigate={onNavigate} />}
    </Sheet>
  );
}

// The bank verifies a reviewed draft and supplies the receipt.
function TransferFlow({ user, start, onClose, onDone, onOrigin, step, onNavigate }: TransferSheetProps & { start: TransferStart }) {
  const [banks, setBanks] = useState<Bank[]>([NOVABANK]);
  const [bank, setBank] = useState(start.to_bank ?? 'NovaBank');
  const [account, setAccount] = useState(start.to_account ?? '');
  const [name, setName] = useState(start.to_name ?? '');
  const [amount, setAmount] = useState(start.amount_vnd ? String(start.amount_vnd) : '');
  const [content, setContent] = useState(start.content ?? '');
  const [signedQr, setSignedQr] = useState(start.qr_payload);
  const [transfer, setTransfer] = useState<Transfer | null>(null);
  const [otp, setOtp] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const internal = bank === 'NovaBank';
  const validAccount = internal ? /^ACC-[A-Z0-9-]{3,30}$/.test(account) : /^\d{6,19}$/.test(account);

  const submitting = useRef(false);
  const confirmationKey = useRef<string | null>(null);

  useEffect(() => {
    let active = true;
    if (start.draftId) {
      request<Transfer>('/transfers/' + encodeURIComponent(start.draftId), user).then(result => {
        if (!active) return;
        setTransfer(result);
        if (result.conversation_id) onOrigin?.({ draftId: result.id, conversationId: result.conversation_id });
      }).catch(err => { if (active) setError(explain(err)); });
    } else {
      api.banks(user).then(list => {
        if (active) setBanks([NOVABANK, ...list.filter(b => b.shortName !== 'NovaBank')]);
      }).catch(() => { /* NovaBank transfers still work */ });
    }
    return () => { active = false; };
  }, [user, start.draftId, onOrigin]);

  useEffect(() => {
    if (transfer?.status !== 'PENDING') return;
    let active = true;
    const timer = window.setInterval(() => {
      request<Transfer>('/transfers/' + transfer.id, user).then(result => {
        if (active) setTransfer(previous => previous && ({ ...previous, ...result }));
      }).catch(err => { if (active) setError(explain(err)); });
    }, 2000);
    return () => { active = false; window.clearInterval(timer); };
  }, [user, transfer?.id, transfer?.status]);

  async function run(action: () => Promise<Transfer>) {
    if (submitting.current) return;
    submitting.current = true;
    setBusy(true);
    setError(null);
    try {
      const result = await action();
      setTransfer(result);
      if (onNavigate && !start.draftId) onNavigate(result.id, 'review');
      else if (onNavigate && result.status !== 'PENDING_OTP') onNavigate(result.id, 'receipt');
      if (result.status === 'COMPLETED' || result.status === 'PENDING') onDone();
    } catch (err) {
      setError(explain(err));
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (signedQr) {
      const payload = signedQr;
      void run(() => api.createTransfer(user, {
        to_account: account, amount_vnd: Number(amount), content: content || undefined, to_name: name || undefined,
      }, payload));
      return;
    }
    void run(() => api.createTransfer(user, {
      to_bank: bank, to_account: account, amount_vnd: Number(amount),
      content: content || undefined, to_name: internal ? undefined : name || undefined,
      source_origin: start.qr_payload ? 'manual' : start.source_origin ?? 'manual',
    }));
  }

  function confirm(event: FormEvent) {
    event.preventDefault();
    // A lost HTTP response must retry the same confirmation, including after an OTP correction.
    const key = confirmationKey.current ??= newKey();
    void run(() => api.confirmTransfer(user, transfer!.id, otp, key, transfer!.confirm_token));
  }

  if (transfer && transfer.status !== 'PENDING_OTP') {
    const completed = transfer.status === 'COMPLETED';
    const pending = transfer.status === 'PENDING';
    const StatusIcon = completed ? CheckCircle2 : pending ? Clock3 : TriangleAlert;
    return (
      <div className="tx-detail">
        <div className="transfer-receipt-status" role="status">
          <span className={`tx-icon tx-icon-lg ${completed ? 'in' : 'out'}`}><StatusIcon size={30} aria-hidden="true" /></span>
          <h3>{completed ? 'Transfer successful' : pending ? 'Transfer pending' : transfer.transaction_id ? 'Transfer failed — money refunded' : 'Transfer failed'}</h3>
        </div>
        {transfer.status === 'PENDING' && <p className="muted" role="status">The simulated receiving bank is processing this transfer. This view updates automatically.</p>}
        <strong className="tx-detail-amount">-{vnd(transfer.amount_vnd)}</strong>
        <dl className="detail-list">
          <div><dt>To</dt><dd>{transfer.to_name || 'Name not verified'}</dd></div>
          <div><dt>Bank</dt><dd>{transfer.to_bank} · {transfer.to_account}</dd></div>
          <div><dt>Content</dt><dd>{transfer.content}</dd></div>
          <div><dt>Reference</dt><dd>{transfer.transaction_id}</dd></div>
          {transfer.balance_vnd !== undefined && <div><dt>New balance</dt><dd>{vnd(transfer.balance_vnd)}</dd></div>}
        </dl>
        {transfer.transaction_id && transfer.status === 'COMPLETED' && <ReceiptButton user={user} transactionId={transfer.transaction_id} />}
        {error && <p className="form-error" role="alert">{error}</p>}
        <button className="primary-button" onClick={onClose}>Done</button>
      </div>
    );
  }

  if (transfer) {
    return (
      // A div, not a form: the create-PIN step renders its own form and forms must not nest.
      <div className="qr-form">
        <TransferOverview amount={transfer.amount_vnd} from={transfer.from_account} to={transfer.to_account}
          bank={transfer.to_bank} recipient={transfer.to_name} fee={transfer.fee_vnd ?? 0} memo={transfer.content} />
        <TransferStepUpGate user={user} transfer={transfer} step={step} onTransfer={result => { setTransfer(result); setOtp(''); }}>
        {({ emailConfirmation }) => step === 'review'
          ? <button className="primary-button" type="button" onClick={() => onNavigate?.(transfer.id, 'otp')}>Continue to verification</button>
          : <>
        {transfer.otp_method === 'email' && !emailConfirmation
          // No PIN yet: create one here; the server then accepts it for this same draft.
          ? <div className="pin-first"><p className="otp-hint"><KeyRound size={18} aria-hidden="true" /><span><strong>Create your transaction PIN.</strong> You will use these 6 digits to confirm this and every future payment.</span></p>
            <PinForm user={user} submitLabel="Save PIN and continue" done={() => setTransfer({ ...transfer, otp_method: 'pin' })} /></div>
          : <p className="otp-hint"><KeyRound size={18} aria-hidden="true" /><span>{emailConfirmation
            ? <>Enter the separate <strong>email verification code</strong> for this transfer. <button type="button" className="link-button" onClick={() => openInbox()}>Open demo inbox</button></>
            : transfer.otp_method === 'totp'
            ? <>Open your <strong>authenticator app</strong> and enter the current 6-digit NovaBank code.</>
            : <>Enter your <strong>6-digit transaction PIN</strong>.</>} Never share it, not even with Nova.</span></p>}
        {error && <div className="form-error" role="alert">{error}</div>}
        {(transfer.otp_method !== 'email' || emailConfirmation) && <form className="qr-form" onSubmit={confirm} noValidate>
        <label className="field">
          <span>{emailConfirmation ? 'Transfer email code' : transfer.otp_method === 'totp' ? 'Authenticator code' : 'Transaction PIN'}</span>
          <input className="otp-input" type={transfer.otp_method === 'pin' ? 'password' : 'text'} inputMode="numeric" autoComplete={transfer.otp_method === 'pin' ? 'off' : 'one-time-code'} maxLength={6} value={otp} placeholder="••••••"
            autoFocus onChange={e => setOtp(e.target.value.replace(/\D/g, '').slice(0, 6))} />
        </label>
        <button className="primary-button" type="submit" disabled={busy || otp.length !== 6}>{busy ? 'Confirming…' : 'Confirm transfer'}</button>
        </form>}
        </>}
        </TransferStepUpGate>
      </div>
    );
  }

  if (start.draftId) return error ? <div className="form-error" role="alert">{error}</div> : <p className="muted">Loading transfer…</p>;

  return (
    <form className="qr-form" onSubmit={submit} noValidate>
      {start.source_origin === 'qr' && <section aria-label="Text from the QR code">
        <strong>Text from the QR code</strong>
        {!internal && <p role="alert">External bank recipient. Check the account before continuing.</p>}
        <p>Check the bank, account and amount. NovaBank has not verified the account name in the image.</p>
        {start.to_name && <p>Encoded name: <q><bdi>{start.to_name}</bdi></q></p>}
        {start.amount_vnd == null && <p>The code has no amount. Enter it below.</p>}
        {!!start.qr_omitted?.length && <p>Unsafe text from the image was omitted.</p>}
      </section>}
      {error && <div className="form-error" role="alert">{error}</div>}
      <div className="field">
        <span>Recipient bank</span>
        <BankPicker banks={banks} value={bank} onChange={b => {
          setBank(b);
          setAccount('');
          if (signedQr) {
            setSignedQr(undefined);
            setAmount('');
          }
        }} />
      </div>
      <label className="field">
        <span>{internal ? 'NovaBank account ID' : 'Account number'}</span>
        <input autoComplete="off" value={account} placeholder={internal ? 'ACC-BOB-001' : '6–19 digits'}
          inputMode={internal ? 'text' : 'numeric'} aria-invalid={account !== '' && !validAccount}
          onChange={e => { setSignedQr(undefined); setAccount(internal ? e.target.value.toUpperCase().trim() : e.target.value.replace(/\D/g, '').slice(0, 19)); }} />
      </label>
      {!internal && (
        <label className="field">
          <span>Recipient name <small>optional</small></span>
          <input value={name} maxLength={50} placeholder="NGUYEN VAN A" onChange={e => { setSignedQr(undefined); setName(e.target.value); }} />
        </label>
      )}
      <label className="field">
        <span>Amount</span>
        <span className="input-suffix">
          <input inputMode="numeric" value={amount ? Number(amount).toLocaleString('en-US') : ''} placeholder="0"
            onChange={e => { if (start.amount_vnd) setSignedQr(undefined); setAmount(e.target.value.replace(/\D/g, '').slice(0, 9)); }} />
          <span aria-hidden="true">VND</span>
        </span>
      </label>
      {!(signedQr && start.amount_vnd) && <div className="amount-chips" aria-label="Quick amounts">
        {AMOUNTS.map(a => <button type="button" key={a} className={Number(amount) === a ? 'is-active' : ''}
          onClick={() => setAmount(String(a))}>{a.toLocaleString('en-US')}</button>)}
      </div>}
      <label className="field">
        <span>Content <small>optional</small></span>
        <input value={content} maxLength={80} placeholder={`${user.name} transfer`} onChange={e => { setSignedQr(undefined); setContent(e.target.value); }} />
      </label>
      <button className="primary-button" type="submit" disabled={busy || !validAccount || Number(amount) < 1000}>
        {busy ? 'Checking…' : 'Continue'}
      </button>
    </form>
  );
}
