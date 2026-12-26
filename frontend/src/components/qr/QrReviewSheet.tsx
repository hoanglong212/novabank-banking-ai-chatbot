import { QrCode } from 'lucide-react';
import { vnd } from '../../format';
import { Sheet } from '../ui/Sheet';
import { QrSafetyNotice, type DecodedQr, type QrDecodeResult, type VietQrDisplay } from './QrSafetyNotice';

const displayFields: [keyof VietQrDisplay['fields'], string][] = [
  ['bank_bin', 'Bank BIN'], ['bank_name', 'Bank'], ['account_no', 'Account'],
  ['amount', 'Amount'], ['add_info', 'Purpose'], ['merchant_name', 'Merchant name'],
];

export function QrReviewSheet({ decoded, onClose }: {
  decoded: QrDecodeResult | null;
  onClose: () => void;
  onReview: (decoded: DecodedQr) => void;
}) {
  if (decoded?.kind === 'vietqr_display') {
    return <Sheet open onClose={onClose} title="Payment details from the QR image">
      <div className="qr-decoded">
        <p>NovaBank has not verified the encoded name. Check the bank, account and amount before starting a transfer.</p><dl className="detail-list">
          {displayFields.map(([key, label]) => {
            const value = decoded.fields[key];
            return value === null ? (key === 'amount' ? <div key={key}><dt>Amount</dt><dd>Missing</dd></div> : null) : <div key={key}><dt>{label}</dt><dd><q><bdi>{value}</bdi></q></dd></div>;
          })}
        </dl>
      </div>
    </Sheet>;
  }
  return <Sheet open={!!decoded} onClose={onClose} title="Text from the QR code">{decoded && (
    <div className="qr-decoded" lang="en">
      <span className="qr-decoded-icon"><QrCode size={29} aria-hidden="true" /></span>
      <h3>{decoded.account_name ? <q><bdi>{decoded.account_name}</bdi></q> : 'Recipient'}</h3>
      <p className="qr-sheet-intro">Check the details read from the image.</p>
      <QrSafetyNotice data={decoded} />
      <dl className="detail-list">
        <div><dt>Bank</dt><dd>{decoded.bank}</dd></div>
        <div><dt>Account</dt><dd>{decoded.account_no}</dd></div>
        <div><dt>Amount</dt><dd>{decoded.amount_vnd ? vnd(decoded.amount_vnd) : 'Missing'}</dd></div>
        {decoded.add_info && <div><dt>Message</dt><dd><q><bdi>{decoded.add_info}</bdi></q></dd></div>}
      </dl>
      <p>Check the bank, account and amount before starting a transfer.</p>
    </div>
  )}</Sheet>;
}
