import { useState } from 'react';
import type { DemoUser } from '../../types';
import { vnd } from '../../format';
import { Operations } from './Operations';
import { Dashboard, type AdminView } from './Dashboard';
import '../../styles/admin-dashboard.css';
import { Knowledge } from '../explore/Knowledge';
import { Research } from './Research';
import { Gateway } from './Gateway';
import { Quarantine } from './Quarantine';
import { Feedback, Field, Loading, send, useOperation, useResource } from '../explore/shared';
import { Pagination } from '../ui/Pagination';
import { bankTime } from './dashboardTypes';

interface Person { id: string; name: string; email: string; role: string; status: string; kyc_status: string }
interface Account { id: string; owner_id: string; balance_vnd: number; status: string }
interface Settings { transfer_fee_vnd: number; transfer_limit_vnd: number; daily_limit_vnd: number; agent_enabled: boolean }
export function AdminConsole({ user }: { user: DemoUser }) {
  const [view, setView] = useState<AdminView>('Overview');
  const canReviewQuarantine = !!user.permissions?.includes('support:write');
  return <div className="page admin-page"><header className="admin-page-heading"><div><p className="admin-eyebrow">NOVABANK / STAFF WORKSPACE</p><h1>Operations</h1><p>Keep the bank moving. Know where to focus.</p></div><span className="admin-role">{user.role === 'admin' ? 'Administrator' : user.role}</span></header><div className="admin-tabs" aria-label="Operations sections">{(['Overview', 'Transactions', 'Customers', 'Settings', 'Knowledge', 'Research', 'Gateway', 'Audit', ...(canReviewQuarantine ? ['Quarantine' as const] : [])] as AdminView[]).map(t => <button className="secondary-button" key={t} aria-pressed={view === t} onClick={() => setView(t)}>{t}</button>)}</div>
    {view === 'Transactions' ? <Operations user={user} /> : view === 'Customers' ? <Customers user={user} /> : view === 'Settings' ? <BankSettings user={user} /> : view === 'Knowledge' ? <Knowledge user={user} manage /> : view === 'Research' ? <Research user={user} /> : view === 'Gateway' ? <Gateway user={user} /> : view === 'Audit' ? <Audit user={user} /> : view === 'Quarantine' && canReviewQuarantine ? <Quarantine user={user} /> : <Dashboard user={user} open={setView} />}
  </div>;
}
function Customers({ user }: { user: DemoUser }) {
  const people = useResource<{ items: Person[] }>(user, '/admin/users'); const accounts = useResource<{ items: Account[] }>(user, '/admin/accounts'); const op = useOperation(); const writable = user.permissions?.includes('settings:write');
  return <div className="service-stack"><Loading state={people} /><Feedback state={op} /><section className="card service-section"><h2 className="card-title">Customers and staff</h2><ul className="service-list">{people.data?.items.map(p => <li key={p.id}><div><strong>{p.name} · {p.id}</strong><small>{p.email}<br />{p.role} · {p.status} · Demo KYC: {p.kyc_status}</small></div>{writable && p.role === 'customer' && p.status !== 'PENDING' && <div className="inline-actions"><button className="secondary-button" disabled={op.busy} onClick={() => void op.run(async () => { if (!window.confirm(`Change sign-in access for ${p.name}? Existing sessions will be revoked.`)) return; await send(user, '/admin/users/' + p.id, { status: p.status === 'ACTIVE' ? 'DISABLED' : 'ACTIVE' }, 'PATCH'); people.reload(); })}>{p.status === 'ACTIVE' ? 'Disable sign-in' : 'Enable sign-in'}</button><button className="link-button" disabled={op.busy} onClick={() => void op.run(async () => { if (!window.confirm(`Change simulated KYC for ${p.name}?`)) return; await send(user, '/admin/users/' + p.id, { kyc_status: p.kyc_status === 'VERIFIED' ? 'UNVERIFIED' : 'VERIFIED' }, 'PATCH'); people.reload(); })}>{p.kyc_status === 'VERIFIED' ? 'Clear demo KYC' : 'Verify demo KYC'}</button></div>}</li>)}</ul></section>
    <section className="card service-section"><h2 className="card-title">Payment accounts</h2><Loading state={accounts} /><ul className="service-list">{accounts.data?.items.map(a => <li key={a.id}><div><strong>{a.id}</strong><small>{a.owner_id} · {a.status} · {vnd(a.balance_vnd)}</small></div>{writable && a.status !== 'CLOSED' && <button className="secondary-button" disabled={op.busy} onClick={() => void op.run(async () => { if (!window.confirm(`Change the state of ${a.id}? This affects payments.`)) return; await send(user, '/admin/accounts/' + a.id, { status: a.status === 'ACTIVE' ? 'FROZEN' : 'ACTIVE' }, 'PATCH'); accounts.reload(); })}>{a.status === 'ACTIVE' ? 'Freeze account' : 'Unfreeze account'}</button>}</li>)}</ul></section></div>;
}
function BankSettings({ user }: { user: DemoUser }) {
  const state = useResource<Settings>(user, '/admin/settings'); const op = useOperation(); const writable = user.permissions?.includes('settings:write');
  return <section className="card service-section"><h2 className="card-title">Payment and assistant settings</h2><Loading state={state} /><Feedback state={op} />{state.data && <form key={JSON.stringify(state.data)} className="service-form" onSubmit={e => { e.preventDefault(); const data = new FormData(e.currentTarget); void op.run(async () => { if (!window.confirm('Apply these payment limits, fee and assistant settings?')) return; await send(user, '/admin/settings', { transfer_fee_vnd: Number(data.get('fee')), transfer_limit_vnd: Number(data.get('limit')), daily_limit_vnd: Number(data.get('daily')), agent_enabled: data.get('agent') === 'on' }, 'PATCH'); state.reload(); op.setMessage('Settings saved. New drafts use the updated fee.'); }); }}><Field label="Transfer fee (VND)"><input name="fee" type="number" min={0} max={100000} required defaultValue={state.data.transfer_fee_vnd} disabled={!writable} /></Field><Field label="Per-transfer limit (VND)"><input name="limit" type="number" min={1000} max={100000000} required defaultValue={state.data.transfer_limit_vnd} disabled={!writable} /></Field><Field label="Daily transfer limit (VND)"><input name="daily" type="number" min={1000} max={200000000} required defaultValue={state.data.daily_limit_vnd} disabled={!writable} /></Field><label className="check-field"><input name="agent" type="checkbox" defaultChecked={state.data.agent_enabled} disabled={!writable} />Enable assistant</label>{writable && <button className="primary-button" disabled={op.busy}>Save settings</button>}</form>}</section>;
}
function Audit({ user }: { user: DemoUser }) {
  const [offset, setOffset] = useState(0);
  const state = useResource<{ items: { id: string; owner_id: string; action: string; resource_id: string; reason_code: string; before_balance_vnd: number | null; after_balance_vnd: number | null; created_at: string }[]; total: number; offset: number; limit: number }>(user, '/admin/audit?offset=' + offset);
  const page = !state.busy && !state.error && state.data?.offset === offset ? state.data : null;
  return <section className="card service-section"><h2 className="card-title">Banking audit</h2><Loading state={state} />
    {page && <>
      {page.items.length ? <div className="audit-table" role="region" aria-label="Banking audit entries" tabIndex={0}>
        <table><thead><tr><th>Time</th><th>Action</th><th>Owner ID</th><th>Resource ID</th><th>Reason code</th></tr></thead>
          <tbody>{page.items.map(event => <tr key={event.id}>
            <td><time dateTime={event.created_at}>{bankTime(event.created_at)}</time></td>
            <td><strong>{event.action.replaceAll('_', ' ')}</strong></td>
            <td><code>{event.owner_id}</code></td>
            <td><code>{event.resource_id}</code></td>
            <td>{event.reason_code}</td>
          </tr>)}</tbody></table>
      </div> : <p className="muted">No banking audit entries on this page.</p>}
      <Pagination offset={page.offset} limit={page.limit} total={page.total} busy={state.busy} change={setOffset} />
    </>}
  </section>;
}
