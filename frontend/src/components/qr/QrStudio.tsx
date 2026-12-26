import { useEffect, useRef, useState } from 'react';
import { ArrowUpRight, ImagePlus, QrCode, ShieldCheck, Upload, LoaderCircle } from 'lucide-react';
import { api } from '../../api';
import type { DemoUser, TransferStart } from '../../types';
import { Feedback, Field, send, useOperation } from '../explore/shared';
import { Sheet } from '../ui/Sheet';
import { QrCamera } from './QrCamera';
import { ReceiveQr } from './ReceiveQr';
import { ImageTransfer } from './ImageTransfer';
import { readQrFile } from './qrReader';
import type { DecodedQr, QrDecodeResult, QrTransferStart } from './QrSafetyNotice';
import { QrReviewSheet } from './QrReviewSheet';
import '../../styles/qr-pay.css';

// Shared with Nova's QR drop target. Images never reach the assistant.
export async function decodeQrImage(user: DemoUser, file: File) {
  return decodeQr(user, await readQrFile(file));
}

async function decodeQr(user: DemoUser, payload: string): Promise<QrDecodeResult> {
  if (!payload.startsWith('NBQR1:') && !payload.startsWith('000201')) throw new Error('This QR code is not a supported payment code. Choose a NovaBank code or VietQR.');
  const result = await send<QrDecodeResult>(user, '/qr/decode', { payload, for_slip: true });
  return result.kind === 'vietqr_display' ? result : { ...result, signedPayload: result.omitted_fields?.length ? undefined : payload };
}

export const toTransfer = (data: DecodedQr): QrTransferStart => ({
  to_bank: data.bank, to_account: data.account_no, amount_vnd: data.amount_vnd,
  to_name: data.account_name, content: data.add_info, qr_omitted: data.omitted_fields,
  qr_payload: data.signedPayload, source_origin: 'qr', qr_security: data.qr_security,
});

export async function slipFromCode(user: DemoUser, decoded: QrDecodeResult): Promise<TransferStart | null> {
  const unsigned = decoded.kind === 'vietqr_display';
  const bank = unsigned ? decoded.fields.bank_bin : decoded.bank;
  const account = unsigned ? decoded.fields.account_no : decoded.account_no;
  const raw = unsigned ? decoded.fields.amount : decoded.amount_vnd;
  const amount = raw == null ? undefined : Number(raw);
  if (!account || (amount !== undefined && (!Number.isSafeInteger(amount) || amount < 1000 || amount > 100000000))) return null;
  const internal = !unsigned && bank === 'NovaBank';
  if (!(internal ? /^ACC-[A-Z0-9-]{3,30}$/i : /^\d{6,19}$/).test(account)) return null;
  let destination = bank;
  if (!internal) {
    const banks = await api.banks(user).catch(() => []);
    const match = banks.find(item => [item.bin, item.code, item.shortName].includes(bank ?? ''));
    if (!match) return null;
    destination = match.bin;
  }
  if (!unsigned) return { ...toTransfer(decoded), to_bank: destination ?? undefined };
  return {to_bank: bank ?? undefined, to_account: account, amount_vnd: amount,
    content: decoded.fields.add_info ?? undefined, to_name: decoded.fields.merchant_name ?? undefined,
    source_origin: 'qr', qr_omitted: decoded.omitted_fields};
}

export function QrStudio({ user, pay }: { user: DemoUser; pay: (start: TransferStart) => void }) {
  const [panel, setPanel] = useState<'receive' | 'image' | 'text' | null>(null);
  const [decoded, setDecoded] = useState<QrDecodeResult | null>(null);
  const [choosingFile, setChoosingFile] = useState(false);
  const upload = useRef<HTMLInputElement>(null);
  const op = useOperation();
  useEffect(() => {
    const input = upload.current;
    const cancel = () => setChoosingFile(false);
    input?.addEventListener('cancel', cancel);
    return () => input?.removeEventListener('cancel', cancel);
  }, []);
  function review(start: TransferStart) { setPanel(null); setDecoded(null); pay(start); }
  async function openCode(value: QrDecodeResult) {
    const slip = await slipFromCode(user, value);
    if (slip) review(slip);
    else setDecoded(value);
  }
  async function readPayload(payload: string) { await op.run(async () => { await openCode(await decodeQr(user, payload)); setPanel(null); }); }
  return <div className="qr-pay-page" lang="en">
    <header className="qr-pay-heading"><div><p className="qr-pay-eyebrow">PAY AND RECEIVE</p><h1>QR Pay<span aria-hidden="true">.</span></h1></div><span className="qr-pay-bank"><ShieldCheck size={16} aria-hidden="true" />NovaBank</span></header>
    <div className="qr-pay-workspace">
      <div className="qr-pay-intro"><h2>Scan a payment code</h2><p>Scan the code to review the recipient.</p></div>
      <QrCamera paused={!!panel || !!decoded || op.busy || choosingFile} onRead={readPayload} />
      <div className="qr-pay-feedback" aria-busy={op.busy}><Feedback state={op} />{op.busy && <p role="status"><LoaderCircle className="qr-spin" size={16} />Reading QR code…</p>}</div>
      <div className="qr-pay-actions" aria-label="QR Pay options">
        <button disabled={op.busy} onClick={() => setPanel('receive')}><span className="qr-action-icon"><QrCode size={25} strokeWidth={1.6} /></span><span>My QR code</span></button>
        <button disabled={op.busy} onClick={() => setPanel('image')}><span className="qr-action-icon"><ImagePlus size={25} strokeWidth={1.6} /></span><span>Read account details from an image</span></button>
        <button disabled={op.busy} onClick={() => { setChoosingFile(true); upload.current?.click(); }}><span className="qr-action-icon"><Upload size={25} strokeWidth={1.6} /></span><span>Upload image</span></button>
      </div>
      <input ref={upload} tabIndex={-1} className="qr-file-input" type="file" accept="image/png,image/jpeg,image/webp" aria-label="Upload NovaBank QR image" onChange={event => { const file = event.target.files?.[0]; event.target.value = ''; setChoosingFile(false); if (file) void op.run(async () => openCode(await decodeQrImage(user, file))); }} />
      <div className="qr-pay-foot"><p><ShieldCheck size={15} aria-hidden="true" />Check the recipient before confirming.</p><button onClick={() => setPanel('text')}>Paste QR text<ArrowUpRight size={14} /></button></div>
    </div>
    <p className="qr-pay-demo">NovaBank demo payment codes.</p>
    <Sheet open={panel === 'receive'} onClose={() => setPanel(null)} title="My QR code"><ReceiveQr user={user} /></Sheet>
    <Sheet open={panel === 'image'} onClose={() => setPanel(null)} title="Read account details from an image"><ImageTransfer user={user} onReview={review} /></Sheet>
    <Sheet open={panel === 'text'} onClose={() => setPanel(null)} title="Paste QR text"><form className="service-form" onSubmit={event => { event.preventDefault(); void readPayload(String(new FormData(event.currentTarget).get('payload'))); }}>
      <p className="qr-sheet-intro">Paste a payment code to review its details.</p><Feedback state={op} /><Field label="QR text"><textarea name="payload" rows={4} maxLength={4000} required placeholder="NBQR1:…" /></Field><button className="primary-button" disabled={op.busy}>{op.busy ? 'Reading…' : 'Read QR code'}</button>
    </form></Sheet>
    <QrReviewSheet decoded={decoded} onClose={() => setDecoded(null)} onReview={value => review(toTransfer(value))} />
  </div>;
}
