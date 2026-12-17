import { ArrowUpRight, QrCode } from 'lucide-react';
import { vnd } from '../../format';
import { Sheet } from '../ui/Sheet';
import { QrSafetyNotice, type DecodedQr, type QrDecodeResult, type VietQrDisplay } from './QrSafetyNotice';

const displayFields: [keyof VietQrDisplay['fields'], string][] = [
  ['bank_bin', 'Bank BIN'], ['bank_name', 'Bank'], ['account_no', 'Account'],
  ['amount', 'Amount'], ['add_info', 'Purpose'], ['merchant_name', 'Merchant name'],
];

export function QrReviewSheet({ decoded, onClose, onReview }: {
  decoded: QrDecodeResult | null;
  onClose: () => void;
  onReview: (decoded: DecodedQr) => void;
}) {
  if (decoded?.kind === 'vietqr_display') {
    return <Sheet open onClose={onClose} title="Real VietQR code: the simulated bank cannot pay it">
      <div className="qr-decoded">
        <dl className="detail-list">
          {displayFields.map(([key, label]) => {
            const value = decoded.fields[key];
            return value === null ? null : <div key={key}><dt>{label}</dt><dd><q><bdi>{value}</bdi></q></dd></div>;
          })}
        </dl>
      </div>
    </Sheet>;
  }
  return <Sheet open={!!decoded} onClose={onClose} title="Thông tin mã QR">{decoded && (
    <div className="qr-decoded" lang="vi">
      <span className="qr-decoded-icon"><QrCode size={29} aria-hidden="true" /></span>
      <h3>{decoded.account_name ? <q><bdi>{decoded.account_name}</bdi></q> : 'Người nhận'}</h3>
      <p className="qr-sheet-intro">Kiểm tra thông tin trước khi mở bản nháp chuyển tiền.</p>
      <QrSafetyNotice data={decoded} />
      <dl className="detail-list">
        <div><dt>Ngân hàng</dt><dd>{decoded.bank}</dd></div>
        <div><dt>Tài khoản</dt><dd>{decoded.account_no}</dd></div>
        <div><dt>Số tiền</dt><dd>{decoded.amount_vnd ? vnd(decoded.amount_vnd) : 'Nhập ở bước tiếp theo'}</dd></div>
        {decoded.add_info && <div><dt>Nội dung</dt><dd><q><bdi>{decoded.add_info}</bdi></q></dd></div>}
      </dl>
      <button className="primary-button" onClick={() => onReview(decoded)}>Kiểm tra chuyển tiền<ArrowUpRight size={17} aria-hidden="true" /></button>
    </div>
  )}</Sheet>;
}
