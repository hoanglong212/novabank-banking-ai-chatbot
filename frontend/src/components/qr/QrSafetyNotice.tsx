import type { TransferStart } from '../../types';

export interface QrSecurity {
  flagged: boolean;
  external_bank: boolean;
  new_recipient_warning: boolean;
  payload_fingerprint: string;
  untrusted_fields: string[];
}
export interface DecodedQr {
  kind?: undefined;
  omitted_fields?: string[];
  bank: string;
  account_no: string;
  account_name?: string;
  amount_vnd?: number;
  add_info?: string;
  source_origin?: 'qr';
  signedPayload?: string;
  qr_security?: QrSecurity;
}
export interface VietQrDisplay {
  kind: 'vietqr_display';
  payable: false;
  omitted_fields?: string[];
  fields: Record<'bank_bin' | 'bank_name' | 'account_no' | 'amount' | 'add_info' | 'merchant_name', string | null>;
  untrusted_fields: (keyof VietQrDisplay['fields'])[];
}
export type QrDecodeResult = DecodedQr | VietQrDisplay;
export type QrTransferStart = TransferStart & { source_origin: 'qr'; qr_security?: QrSecurity };

export function QrSafetyNotice({ data }: { data: DecodedQr }) {
  const external = data.qr_security?.external_bank ?? data.bank !== 'NovaBank';
  return <div className="qr-source-notice" role="note">
    <p><strong>Text from the QR code.</strong> Check the encoded name and message before continuing.</p>
    {external && <p role="alert"><strong>External bank recipient.</strong> Verify the bank and account independently. NovaBank has not verified the encoded name.</p>}
  </div>;
}
