import { useState } from 'react';
import type { DemoUser } from '../../types';
import { Feedback, Field, Loading, send, useOperation, useResource } from '../explore/shared';

export interface QuarantinedSource {
  source_id: string;
  owner_id: string;
  reason: string;
  rule_id: string;
  created_at: string;
  released_at: null;
}

export interface QuarantineResponse {
  items: QuarantinedSource[];
}

export function Quarantine({ user }: { user: DemoUser }) {
  const sources = useResource<QuarantineResponse>(user, '/agent/quarantine');
  const operation = useOperation();
  const [selected, setSelected] = useState<string | null>(null);
  const [reason, setReason] = useState('');
  const [validation, setValidation] = useState('');

  function submit(sourceId: string) {
    const explanation = reason.trim();
    if (explanation.length < 5 || explanation.length > 300) {
      setValidation('Enter a reason between 5 and 300 characters.');
      return;
    }
    setValidation('');
    if (!window.confirm(`Release quarantined source ${sourceId}?`)) return;
    void operation.run(async () => {
      await send(user, '/agent/quarantine/' + encodeURIComponent(sourceId) + '/release', { reason: explanation });
      setSelected(null);
      setReason('');
      sources.reload();
      operation.setMessage(`Released ${sourceId}.`);
    });
  }

  return <section className="card service-section">
    <h2 className="card-title">Quarantined sources</h2>
    <Loading state={sources} />
    <Feedback state={operation} />
    {!sources.busy && !sources.error && sources.data?.items.length === 0 &&
      <p className="muted">No active quarantined sources.</p>}
    {!sources.error && <ul className="service-list">
      {sources.data?.items.map(source => <li key={source.source_id}>
        <div>
          <strong>{source.source_id}</strong>
          <small>Owner: {source.owner_id} · Rule: {source.rule_id}</small>
          <p>{source.reason}</p>
          <small className="muted">Quarantined {new Date(source.created_at).toLocaleString('en-GB', { timeZone: 'Asia/Ho_Chi_Minh' })}</small>
        </div>
        {selected === source.source_id ? <form className="service-form quarantine-release-form" onSubmit={event => { event.preventDefault(); submit(source.source_id); }}>
          <Field label={`Reason for releasing ${source.source_id}`}>
            <textarea value={reason} minLength={5} maxLength={300} required disabled={operation.busy}
              onChange={event => { setReason(event.target.value); setValidation(''); }} />
          </Field>
          {validation && <p className="form-error" role="alert">{validation}</p>}
          <div className="inline-actions">
            <button className="primary-button" disabled={operation.busy}>Confirm release</button>
            <button type="button" className="secondary-button" disabled={operation.busy}
              onClick={() => { setSelected(null); setReason(''); setValidation(''); }}>Cancel</button>
          </div>
        </form> : <button className="secondary-button" disabled={operation.busy}
          onClick={() => { setSelected(source.source_id); setReason(''); setValidation(''); }}>Review release</button>}
      </li>)}
    </ul>}
  </section>;
}
