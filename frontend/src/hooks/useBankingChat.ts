import { useCallback, useEffect, useRef, useState } from 'react';
import { api, streamMessage } from '../api';
import type { ChatMessage, Conversation, DemoUser, DocumentReference, Health, ToolEvent } from '../types';

// Owns session state and request coordination. Presentation components do not call the API.
export function useBankingChat(user: DemoUser, enabled = true) {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [selection, setSelection] = useState<{ id: string; ownerId: string; } | null>(null);
  const selectionVersion = useRef(0);
  const active = selection?.ownerId === user?.id ? selection?.id ?? null : null;
  const setActive = useCallback((id: string | null) => {
    selectionVersion.current += 1;
    setSelection(id && user ? { id, ownerId: user.id } : null);
  }, [user]);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [events, setEvents] = useState<ToolEvent[]>([]);
  const [historyRevision, setHistoryRevision] = useState(0);
  const [activityRevision, setActivityRevision] = useState(0);
  const [health, setHealth] = useState<Health | null>(null);
  const [draft, setDraft] = useState('');
  const [documentContexts, setDocumentContexts] = useState<Record<string, DocumentReference>>({});
  const documentKey = user.id + ':' + (active ?? 'new');
  const documentContext = documentContexts[documentKey] ?? null;
  function setDocumentContext(doc: DocumentReference | null) {
    setDocumentContexts(previous => {
      const next = { ...previous };
      if (doc) next[documentKey] = doc; else delete next[documentKey];
      return next;
    });
  }
  const maxDraftLength = documentContext ? 1000 : 4000;
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState('');
  const [defenseProfile, setDefenseProfile] = useState<'baseline' | 'defended'>('defended');
  const [error, setError] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const scrollerRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const pending = useRef<{ controller: AbortController; runId?: string; stopping: boolean } | null>(null);

  useEffect(() => () => {
    pending.current?.controller.abort();
    pending.current = null;
  }, [user, enabled]);

  async function stopResponse() {
    const request = pending.current;
    if (!request) return;
    request.stopping = true;
    request.controller.abort();
    setProgress('Stopping response…');
    try {
      if (request.runId) await api.cancelRun(user, request.runId);
      setMessages(previous => previous.filter(m => !m.id.startsWith('stream-')));
    } catch {
      setError('Stop requested, but the server could not confirm it. Check the conversation before trying again.');
    } finally {
      if (pending.current === request) { pending.current = null; setBusy(false); setProgress(''); setActivityRevision(n => n + 1); }
    }
  }

  useEffect(() => {
    if (!enabled) return;
    let alive = true;
    api.health().then(status => {
      if (alive) setHealth(status);
    }).catch(err => {
      if (alive) setError(err.message + ' · Unable to connect to the support server.');
    });
    return () => {
      alive = false;
    };
  }, [enabled]);

  useEffect(() => {
    if (!user || !enabled) return;
    let cancelled = false;
    setActive(null);
    const initialSelectionVersion = selectionVersion.current;
    setMessages([]);
    setEvents([]);
    setError(null);
    setConversations([]);
    setDraft('');
    setDocumentContexts({});
    api.listConversations(user).then(list => {
      if (cancelled) return;
      setConversations(list);
      if (list[0] && selectionVersion.current === initialSelectionVersion) setActive(list[0].id);
    }).catch(err => {
      if (!cancelled) setError(err.message);
    });
    return () => {
      cancelled = true;
    };
  }, [user, enabled, setActive]);

  useEffect(() => {
    if (!user || !active) {
      setMessages([]);
      setEvents([]);
      return;
    }
    let cancelled = false;
    Promise.all([api.messages(user, active), api.toolEvents(user, active)]).then(([chat, log]) => {
      // A history read started by selecting a new conversation must not erase
      // live text that arrived while that read was in flight.
      if (cancelled || pending.current) return;
      setMessages(chat);
      setEvents(log);
    }).catch(err => {
      if (!cancelled) setError(err.message);
    });
    return () => {
      cancelled = true;
    };
  }, [user, active, historyRevision]);

  useEffect(() => {
    if (messages.length === 0 && !busy) {
      scrollerRef.current?.scrollTo({ top: 0 });
      return;
    }
    endRef.current?.scrollIntoView({ behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
  }, [messages, busy]);

  const refreshConversations = useCallback(async (who: DemoUser) => setConversations(await api.listConversations(who)), []);

  // A new chat is created lazily by the first message, so empty conversations never pile up.
  function startConversation() {
    if (busy) return;
    setActive(null);
    setDocumentContexts(previous => { const next = { ...previous }; delete next[user.id + ':new']; return next; });
    setError(null);
    textareaRef.current?.focus();
  }

  async function deleteConversation(id: string) {
    if (!user || busy || !window.confirm('Delete this conversation?')) return;
    setBusy(true);
    try {
      await api.deleteConversation(user, id);
      const fresh = await api.listConversations(user);
      setConversations(fresh);
      if (active === id) setActive(fresh[0]?.id ?? null);
    } catch (err) {
      setError((err as Error).message);
    }
    finally {
      setBusy(false);
    }
  }

  async function sendMessage(value = draft, fresh = false, selectedDocument?: DocumentReference | null) {
    if (!user || busy || !value.trim()) return;
    const doc = selectedDocument === undefined ? (fresh ? null : documentContext) : selectedDocument;
    const visibleContent = value.trim();
    if (doc && visibleContent.length > 1000) { setError('Questions about a document can contain up to 1,000 characters. Shorten your question before sending.'); return; }
    const content = doc ? `Document ${doc.id}: ${visibleContent}` : visibleContent;
    if (content.length > 4000) { setError('Your question is too long. Shorten it before sending.'); return; }
    const request = { controller: new AbortController(), stopping: false, runId: undefined as string | undefined };
    pending.current = request;
    setBusy(true);
    setDraft('');
    setError(null);
    try {
      let id = fresh ? null : active;
      if (!id) {
        const created = await api.createConversation(user, (doc ? `${doc.name} · ${visibleContent}` : visibleContent).slice(0, 55));
        id = created.id;
        if (doc) setDocumentContexts(previous => {
          const next = { ...previous, [user.id + ':' + created.id]: doc };
          delete next[user.id + ':new'];
          return next;
        });
        setActive(created.id);
      }
      if (request.controller.signal.aborted || pending.current !== request) return;
      // Render local user intent promptly; authoritative history is reloaded after completion.
      setMessages(previous => [...(fresh ? [] : previous), {
        id: 'pending-' + Date.now(), conversation_id: id!, role: 'user', content, created_at: new Date().toISOString(), ...(doc ? { document:doc } : {}),
      }]);
      const response = health?.agent_mode === 'service' || (user.role && user.role !== 'customer')
        ? await streamMessage(user, id, content, defenseProfile, setProgress, {
          signal: request.controller.signal,
          run: runId => { request.runId = runId; },
          text: text => {
            if (pending.current !== request || request.controller.signal.aborted) return;
            const message = { id: 'stream-' + id, conversation_id: id!, role: 'assistant' as const, content: text, created_at: new Date().toISOString() };
            setMessages(previous => [...previous.filter(m => m.id !== message.id), message]);
          },
        })
        : await api.sendMessage(user, id, content, request.controller.signal);
      if (request.controller.signal.aborted || pending.current !== request) return;
      const [chat, log] = await Promise.all([api.messages(user, id), api.toolEvents(user, id)]);
      if (request.controller.signal.aborted || pending.current !== request) return;
      setMessages(chat);
      setEvents(log);
      await refreshConversations(user);
      if (response.message.role !== 'assistant') throw new Error('Unexpected backend response');
    } catch (err) {
      if (request.controller.signal.aborted || pending.current !== request) return;
      setError((err as Error).message + ' · Your message may have been saved. Check the conversation before sending it again.');
      if (active) api.messages(user, active).then(setMessages).catch(() => { });
    } finally {
      if (pending.current === request && !request.stopping) {
        pending.current = null; setBusy(false); setProgress('');
        setActivityRevision(n => n + 1);
      }
    }
  }

  const activeTitle = conversations.find(conversation => conversation.id === active)?.title;
  const pickSuggestion = (text: string) => {
    setDraft(text);
    textareaRef.current?.focus();
  };

  return {
    user,
    conversations,
    active,
    setActive,
    messages,
    activityRevision,
    events,
    health,
    draft,
    setDraft,
    documentContext,
    setDocumentContext,
    forgetDocument: (id:string) => setDocumentContexts(previous => Object.fromEntries(Object.entries(previous).filter(([,doc]) => doc.id !== id))),
    maxDraftLength,
    askDocument: (doc: DocumentReference, question: string, fresh = false) => {
      if (!fresh) setDocumentContext(doc);
      return sendMessage(question, fresh, doc);
    },
    busy,
    progress, defenseProfile, setDefenseProfile,
    error,
    setError,
    endRef,
    scrollerRef,
    textareaRef,
    startConversation,
    reloadMessages: () => setHistoryRevision(n => n + 1),
    deleteConversation,
    sendMessage,
    stopResponse,
    activeTitle,
    pickSuggestion,
    askNew: (text: string) => sendMessage(text, true),
  };
}
