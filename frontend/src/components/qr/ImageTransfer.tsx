import { useEffect, useRef, useState } from 'react';
import { ImagePlus, ArrowUpRight, RefreshCw, LoaderCircle } from 'lucide-react';
import type { Bank, DemoUser, TransferStart } from '../../types';
import { Field, Loading, useResource } from '../explore/shared';
import { recognizeBankImage } from './recognizeBankImage';
import { paymentImageText } from './paymentImageText';

export function ImageTransfer({ user, onReview }: { user: DemoUser; onReview: (start: TransferStart) => void }) {
  const banks = useResource<Bank[]>(user, '/vietqr/banks');
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState('');
  const [error, setError] = useState('');
  const [bank, setBank] = useState('');
  const [account, setAccount] = useState('');
  const [reading, setReading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [attempt, setAttempt] = useState(0);
  const [notice, setNotice] = useState('');
  const [checked, setChecked] = useState(false);
  const controller = useRef<AbortController | null>(null);
  useEffect(() => {
    if (!file) return;
    const url = URL.createObjectURL(file); setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);
  useEffect(() => {
    if (!file || !banks.data) return;
    const task = new AbortController(); controller.current = task;
    setReading(true); setProgress(0); setError(''); setNotice(''); setChecked(false);
    void recognizeBankImage(file, task.signal, setProgress).then(result => {
      if (task.signal.aborted) return;
      const found = paymentImageText(result.text, banks.data!);
      setBank(found.bank); setAccount(found.account);
      const hints = [];
      if (!found.bank) hints.push(found.bankHint ? `The bank in the image is not recognised. Choose a supported bank.` : 'Choose the bank shown in the image.');
      if (found.candidates.length > 1) hints.push('Several accounts are visible. Enter the intended account.');
      else if (!found.account) hints.push('The account number is unclear. Check the image and enter it below.');
      if (result.confidence < 70) hints.push('Check each digit against the image.');
      setNotice(hints.join(' ') || 'Check the bank and every digit against the image before continuing.');
    }).catch(reason => {
      if (!task.signal.aborted) setError(reason instanceof Error ? reason.message : 'The image could not be read. Try again or enter the details below.');
    }).finally(() => { if (!task.signal.aborted) setReading(false); });
    return () => { task.abort(); if (controller.current === task) controller.current = null; };
  }, [file, banks.data, attempt]);
  function cancelReading() {
    controller.current?.abort(); setReading(false);
    setNotice('Reading stopped. Enter the details below.');
  }
  function choose(value?: File) {
    if (!value) return;
    if (!['image/png', 'image/jpeg', 'image/webp'].includes(value.type)) { setError('Choose a PNG, JPG or WebP image.'); return; }
    if (value.size > 8 * 1024 * 1024) { setError('Choose an image smaller than 8 MB.'); return; }
    controller.current?.abort(); setError(''); setFile(value); setBank(''); setAccount(''); setChecked(false); setNotice('');
  }
  return <div className="qr-image-transfer">
    <p className="qr-sheet-intro">Choose an image showing the bank and account number, then check the details.</p>
    <input ref={input} tabIndex={-1} className="qr-file-input" type="file" accept="image/png,image/jpeg,image/webp" aria-label="Account details image" onChange={event => { choose(event.target.files?.[0]); event.target.value = ''; }} />
    {preview ? <div className="qr-image-preview"><img src={preview} alt="Selected account image" /><button className="secondary-button" onClick={() => input.current?.click()}><RefreshCw size={16} />Change image</button></div>
      : <button className="qr-image-drop" onClick={() => input.current?.click()} onDragOver={event => event.preventDefault()} onDrop={event => { event.preventDefault(); choose(event.dataTransfer.files[0]); }}><ImagePlus size={34} strokeWidth={1.5} /><strong>Choose account image</strong><span>PNG, JPG or WebP · Up to 8 MB</span></button>}
    {error && <p role="alert" className="form-error">{error}</p>}
    {file && <>
      {reading ? <div className="qr-ocr-status"><div role="status"><LoaderCircle className="qr-spin" size={18} /><span>{progress ? `Reading account details · ${progress}%` : 'Starting image reader…'}</span></div><progress aria-label="Image reader progress" max={100} value={progress} /><button type="button" className="link-button" onClick={cancelReading}>Stop and enter manually</button></div>
        : <div className="qr-ocr-status"><p role="status">{notice}</p><button type="button" className="link-button" disabled={!banks.data} onClick={() => setAttempt(value => value + 1)}><RefreshCw size={14} />Read image again</button></div>}
      <p className="qr-ocr-private">This image is read on your device.</p>
      <form className="service-form" onSubmit={event => { event.preventDefault(); if (!reading && checked) { const start: TransferStart & { source_origin: 'ocr' } = { to_bank: bank.trim(), to_account: account.trim(), source_origin: 'ocr' }; onReview(start); } }}>
      <Loading state={banks} />
      <Field label="Bank"><select disabled={reading} value={bank} onChange={event => { setBank(event.target.value); setChecked(false); }} required><option value="">Choose bank</option>{banks.data?.map(item => <option key={item.bin} value={item.shortName === 'NovaBank' ? 'NovaBank' : item.bin}>{item.shortName}</option>)}</select></Field>
      <Field label="Account number"><input disabled={reading} value={account} onChange={event => { setAccount(event.target.value); setChecked(false); }} required maxLength={40} pattern={bank === 'NovaBank' ? 'ACC-[A-Z0-9-]{3,30}' : '[0-9]{6,19}'} autoComplete="off" /></Field>
      <label className="qr-ocr-confirm"><input type="checkbox" checked={checked} disabled={reading || !bank || !account} required onChange={event => setChecked(event.target.checked)} /><span>I checked the bank and account number against the image.</span></label>
      <button className="primary-button" disabled={reading || !checked || !bank.trim() || !account.trim()}>Review transfer<ArrowUpRight size={17} /></button>
    </form></>}
  </div>;
}
