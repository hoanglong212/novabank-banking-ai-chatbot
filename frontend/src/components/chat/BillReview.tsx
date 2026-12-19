import { useState } from 'react';
import { ReceiptText } from 'lucide-react';
import type { DemoUser } from '../../types';
import { vnd } from '../../format';
import type { Bill } from '../explore/Bills';
import { useProducts } from '../explore/useProducts';
import { ConfirmAction, Feedback, Field, Loading } from '../explore/shared';

// Chat only opens this panel. All amounts, IDs and accounts come from the bank.
export function BillReview({ user }: { user: DemoUser }) {
  const p = useProducts<Bill>(user, 'bills');
  const [selected, setSelected] = useState('');
  const accounts = p.accounts.data?.items.filter(a => a.status === 'ACTIVE') ?? [];
  const account = accounts.find(a => a.id === selected) ?? accounts[0];
  const unpaid = p.state.data?.items.filter(b => b.status === 'UNPAID') ?? [];
  const ready = !p.state.busy && !p.accounts.busy && !p.state.error && !p.accounts.error;
  return <section className="card bill-review" aria-label="Unpaid bill review">
    <header className="rail-head"><h2><ReceiptText size={18} aria-hidden="true" /> Unpaid bills</h2>
      {ready && <strong>{vnd(unpaid.reduce((sum, bill) => sum + bill.amount_vnd, 0))}</strong>}
    </header>
    <Loading state={p.state} /><Loading state={p.accounts} /><Feedback state={p.op} />
    {ready && (unpaid.length === 0 ? <p role="status">No unpaid bills remaining.</p> : <>
      {account ? <Field label="Pay from"><select value={account.id} onChange={e => setSelected(e.target.value)}>
        {accounts.map(a => <option key={a.id} value={a.id}>{a.id} · {vnd(a.balance_vnd)}</option>)}
      </select></Field> : <p>No active payment account.</p>}
      {unpaid.map(bill => <div key={bill.id} className="bill-review-row">
        <div><strong>{bill.provider}</strong><small>Due {bill.due_date}</small></div>
        <strong>{vnd(bill.amount_vnd)}</strong>
        <button className="secondary-button" disabled={!account || p.op.busy || !!p.draft}
          aria-label={'Review ' + bill.provider} onClick={() => p.prepare({
            kind: 'PAY_BILL', resource_id: bill.id, account_id: account.id,
          })}>Review</button>
      </div>)}
    </>)}
    <ConfirmAction user={user} draft={p.draft} close={() => p.setDraft(null)} done={p.complete} />
  </section>;
}
