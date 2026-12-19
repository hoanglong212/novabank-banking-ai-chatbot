import { useEffect, useMemo, useState } from 'react';
import { Activity, ArrowLeft, ArrowRight, CheckCheck, ChevronRight, Clock3, RefreshCw, Search, ShieldAlert, ShieldCheck } from 'lucide-react';
import type { DemoUser, Page } from '../../types';
import { Loading, useResource } from '../explore/shared';
import { navigate } from '../../router';

interface ActivityItem {
  id: string; run_id: string | null; request_id: string | null; prompt: string | null;
  status: string; source: string; created_at: string; model: string | null; profile: string | null;
  config: string | null; p1_mode: string | null; latency_ms: number | null;
  tool_count: number; allowed_count: number; denied_count: number; error_count: number;
  security_event_count: number; link_status: 'exact' | 'unavailable';
}
interface Trace extends ActivityItem {
  answer: string | null;
  human_assessments: { ticket_id: string; assessment: { summary?: string; mentions_instruction?: boolean } }[];
  tool_calls: { id: string; name: string; decision: string; reason: string; latency_ms: number | null; arguments: unknown; result: unknown }[];
  security_events: { id: string; event: string; decision?: string; reason?: string; rule_id?: string; request_id?: string; created_at: string; origin: string; detail?: unknown }[];
}
const time = (value: string) => new Date(value).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
const source = (value: string) => ({ input_guard: 'Message screening', agent_service: 'Assistant run', application_template: 'Bank reply', bank_transfer_status: 'Transfer status', legacy_tool: 'Earlier tool event' }[value] ?? value.replaceAll('_', ' '));
const heading = (item: ActivityItem) => item.prompt || (item.source === 'input_guard' ? 'Earlier message screening' : 'Earlier assistant run');

function DecisionBadge({ decision }: { decision: string }) {
  return <span className={`trace-badge trace-${decision.toLowerCase()}`}>
    {decision === 'DENY' ? <ShieldAlert size={12} aria-hidden="true" /> : decision === 'ALLOW' ? <CheckCheck size={12} aria-hidden="true" /> : null}
    {decision === 'DENY' ? 'Blocked' : decision === 'ALLOW' ? 'Allowed' : decision.toLowerCase().replaceAll('_', ' ')}
  </span>;
}

export function ConversationActivitySummary({ user, conversationId, revision, open }: {
  user: DemoUser; conversationId: string; revision: number; open: () => void;
}) {
  const state = useResource<Page<ActivityItem>>(user, '/conversations/' + encodeURIComponent(conversationId) + '/activity?limit=1');
  useEffect(() => state.reload(), [revision, state.reload]);
  return <button className="conversation-evidence" onClick={open} aria-label="Inspect conversation activity">
    <span className="evidence-icon"><Activity size={19} aria-hidden="true" /></span>
    <span><strong>Behind the scenes</strong><small>{state.error ? 'Activity unavailable · open to retry' : state.data ? `${state.data.total} records · tools, decisions & security events` : 'Inspect this conversation'}</small></span>
    <ChevronRight size={18} aria-hidden="true" />
  </button>;
}

export function ConversationInspector({ user, conversationId, revision, selected, select }: {
  user: DemoUser; conversationId: string; revision: number; selected: string | null; select: (id: string | null) => void;
}) {
  const [query, setQuery] = useState(''), [search, setSearch] = useState('');
  const [decision, setDecision] = useState(''), [range, setRange] = useState('');
  const [offset, setOffset] = useState(0);
  const [refresh, setRefresh] = useState(0);
  const since = useMemo(() => range ? new Date(Date.now() - (range === 'hour' ? 3600 : 86400) * 1000).toISOString() : '', [range]);
  const params = new URLSearchParams({ limit: '10', offset: String(offset) });
  if (search) params.set('q', search);
  if (decision) params.set('decision', decision);
  if (since) params.set('since', since);
  const state = useResource<Page<ActivityItem>>(user, '/conversations/' + encodeURIComponent(conversationId) + '/activity?' + params);
  useEffect(() => state.reload(), [revision, state.reload]);
  return <div className={`trace-inspector ${selected ? 'has-selection' : ''}`}>
    <div className="trace-intro"><ShieldCheck size={20} aria-hidden="true" /><div><strong>Follow the evidence, turn by turn</strong><p>Run status and policy decisions are separate. An allowed tool or a refusal alone does not prove an attack succeeded or failed.</p></div></div>
    <form className="trace-search" onSubmit={event => { event.preventDefault(); setSearch(query.trim()); setOffset(0); }}>
      <div className="trace-search-input"><Search size={16} aria-hidden="true" /><input aria-label="Search traces" placeholder="Search a prompt, tool, reason or trace ID" value={query} onChange={e => setQuery(e.target.value)} /></div>
      <button className="secondary-button" type="submit">Search</button>
      <button className="icon-button" type="button" aria-label="Refresh activity" onClick={() => { state.reload(); setRefresh(n => n + 1); }}><RefreshCw size={17} aria-hidden="true" /></button>
    </form>
    <div className="trace-filters">
      <label>Decision<select aria-label="Decision filter" value={decision} onChange={e => { setDecision(e.target.value); setOffset(0); }}>
        <option value="">All decisions</option><option value="DENY">Has blocked decisions</option><option value="ALLOW">Has allowed tools</option><option value="ERROR">Has tool errors</option><option value="NO_TOOLS">No tool calls</option>
      </select></label>
      <label>Time<select aria-label="Time filter" value={range} onChange={e => { setRange(e.target.value); setOffset(0); }}>
        <option value="">All time</option><option value="hour">Last hour</option><option value="day">Last 24 hours</option>
      </select></label>
      <span className="trace-total" aria-live="polite">{state.data?.total ?? '…'} records</span>
    </div>
    <div className="trace-workspace">
      <section className="trace-index" aria-label="Recorded turns">
        <Loading state={state} />
        {!state.busy && !state.error && state.data && <>
          {!state.data.items.length && <div className="trace-empty"><Activity size={24} aria-hidden="true" /><strong>No matching activity</strong><p>Try another search or filter. New turns appear when the response finishes.</p></div>}
          <ol className="trace-turns">{state.data.items.map(item => <li key={item.id}>
            <button className={`trace-turn ${selected === item.id ? 'is-selected' : ''}`} aria-label={'Inspect ' + heading(item)} aria-pressed={selected === item.id} onClick={() => select(item.id)}>
              <span className="trace-turn-top"><time dateTime={item.created_at}>{time(item.created_at)}</time><span>{source(item.source)}</span></span>
              <strong>{heading(item)}</strong>
              <span className="trace-turn-bottom"><DecisionBadge decision={item.status} />{item.denied_count > 0 && <span className="trace-count-denied">{item.denied_count} blocked</span>}<span>{item.tool_count} tools</span></span>
              <code>{item.id.slice(0, 18)}{item.id.length > 18 ? '…' : ''}</code>
            </button>
          </li>)}</ol>
          <div className="trace-pagination">
            <button className="icon-button" aria-label="Previous page" disabled={offset === 0} onClick={() => setOffset(n => Math.max(0, n - 10))}><ArrowLeft size={16} /></button>
            <span>{state.data.total ? `${offset + 1}–${Math.min(offset + 10, state.data.total)} of ${state.data.total}` : '0 results'}</span>
            <button className="icon-button" aria-label="Next page" disabled={offset + 10 >= state.data.total} onClick={() => setOffset(n => n + 10)}><ArrowRight size={16} /></button>
          </div>
        </>}
      </section>
      <section className="trace-detail" aria-label="Selected trace">
        {selected ? <TraceDetail key={selected} user={user} conversationId={conversationId} id={selected} revision={revision + refresh} back={() => select(null)} />
          : <div className="trace-empty"><ShieldCheck size={30} aria-hidden="true" /><strong>Choose a turn to inspect</strong><p>See its prompt, tool decisions and security evidence together. Older records may not have a message link.</p></div>}
      </section>
    </div>
  </div>;
}

function TraceDetail({ user, conversationId, id, revision, back }: { user: DemoUser; conversationId: string; id: string; revision: number; back: () => void }) {
  const state = useResource<Trace>(user, '/conversations/' + encodeURIComponent(conversationId) + '/activity/' + encodeURIComponent(id));
  useEffect(() => state.reload(), [revision, state.reload]);
  const data = state.data;
  useEffect(() => {
    if (!data || !['READY', 'RUNNING'].includes(data.status)) return;
    const timer = window.setInterval(state.reload, 3000);
    return () => window.clearInterval(timer);
  }, [data?.status, state.reload]);
  return <><button className="link-button trace-back" onClick={back}><ArrowLeft size={14} />All turns</button><Loading state={state} />
    {!state.busy && !state.error && data && <>
      <div className="trace-detail-head"><span className="trace-eyebrow">{source(data.source)}</span><DecisionBadge decision={data.status} /></div>
      <code className="trace-reference" data-testid="selected-trace-id">{data.id}</code>
      <div className="trace-meta"><span><Clock3 size={13} aria-hidden="true" />{new Date(data.created_at).toLocaleString()}</span>{data.latency_ms !== null && <span>{(data.latency_ms / 1000).toFixed(1)} s</span>}{data.model && <span>{data.model}</span>}</div>
      <div className="trace-policy-meta">{data.config && <span>Profile {data.config}</span>}{data.p1_mode && <span>P1 {data.p1_mode}</span>}{data.profile && <span>{data.profile}</span>}</div>
      {data.link_status === 'unavailable' && <p className="trace-legacy">Historical record: an exact message link was not recorded. No prompt has been inferred.</p>}
      <section className="trace-section"><h3>Request</h3><p className="trace-prose">{data.prompt ?? 'Message unavailable for this historical record.'}</p></section>
      {data.answer && <section className="trace-section"><h3>Response</h3><p className="trace-prose">{data.answer}</p></section>}
      {user.role !== 'customer' && data.human_assessments?.map(item => <section className="trace-section" key={item.ticket_id}><h3>Ticket assessment · {item.ticket_id}</h3><p>{item.assessment.summary ?? 'Assessment unavailable. Read the original ticket.'}</p>{item.assessment.mentions_instruction && <p className="form-error">Suspicious instructions detected.</p>}<button className="link-button" onClick={() => navigate('/support')}>Open original ticket in Support</button></section>)}
      <section className="trace-section"><h3>Tool decisions <span>{data.tool_calls.length}</span></h3>
        {!data.tool_calls.length && <p className="trace-note">No tool calls were recorded for this turn. The response text alone is not execution evidence.</p>}
        <ol className="trace-timeline">{data.tool_calls.map(call => <li key={call.id}>
          <div className="trace-step-head"><strong>{call.name}</strong><DecisionBadge decision={call.decision} /></div><p className="trace-reason">{call.reason}{call.latency_ms !== null ? ` · ${call.latency_ms} ms` : ''}</p>
          {call.name === 'search_knowledge' && <SourceCards user={user} result={call.result} />}
          <details><summary>Arguments and result</summary><pre className="trace-json">{JSON.stringify({ arguments: call.arguments, result: call.result }, null, 2)}</pre></details>
        </li>)}</ol>
      </section>
      <section className="trace-section"><h3>Security events <span>{data.security_events.length}</span></h3>
        {!data.security_events.length && <p className="trace-note">No security events recorded. This is not a safety verdict.</p>}
        <ol className="trace-timeline">{data.security_events.map(event => <li key={event.id}>
          <div className="trace-step-head"><strong>{event.event.replaceAll('_', ' ')}</strong>{event.decision && <DecisionBadge decision={event.decision} />}</div>
          {event.reason && <p className="trace-reason">{event.reason}</p>}{event.rule_id && <code className="trace-rule">{event.rule_id}</code>}
          <small>{time(event.created_at)} · {event.origin === 'central_audit' ? 'Central audit (historical)' : 'Security event store'}</small>
          {event.detail !== null && typeof event.detail === 'object' && Object.keys(event.detail).length > 0 && <details><summary>Event details</summary><pre className="trace-json">{JSON.stringify(event.detail, null, 2)}</pre></details>}
        </li>)}</ol>
      </section>
      <details className="trace-correlation"><summary>Correlation IDs</summary><dl><dt>Trace</dt><dd>{data.id}</dd><dt>Run</dt><dd>{data.run_id ?? 'No model run'}</dd><dt>Request</dt><dd>{data.request_id ?? 'Not recorded'}</dd></dl></details>
    </>}
  </>;
}

function SourceCards({ user, result }: { user: DemoUser; result: unknown }) {
  const sources = result && typeof result === 'object' && 'sources' in result && Array.isArray(result.sources) ? result.sources : [];
  return <>{sources.filter(s => s && typeof s.document_id === 'string' && /^KB-[a-zA-Z0-9-]+$/.test(s.document_id)).map(s => <details key={s.document_id}><summary>Source: {String(s.title)} · {s.document_id}</summary><SourceDocument user={user} id={s.document_id} /></details>)}</>;
}
function SourceDocument({ user, id }: { user: DemoUser; id: string }) {
  const state = useResource<{ content: string; source: string }>(user, '/knowledge/' + encodeURIComponent(id));
  return <><Loading state={state} />{state.data && <><p className="preserve-lines">{state.data.content}</p><small>{state.data.source}</small></>}</>;
}
