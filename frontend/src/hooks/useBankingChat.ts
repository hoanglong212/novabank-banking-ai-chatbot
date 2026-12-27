import { useCallback, useEffect, useRef, useState } from 'react';
import { api, request as apiRequest, streamMessage } from '../api';
import type { ChatAttachment, ChatMessage, Conversation, DemoUser, Health, ToolEvent } from '../types';

// Owns session state and request coordination. Presentation components do not call the API.
export function useBankingChat(user: DemoUser, enabled = true) {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [selection, setSelection] = useState<{ id: string; ownerId: string; } | null>(null);
  const [draftAttachment, setDraftAttachment] = useState<ChatAttachment | null>(null);
  const [attachments, setAttachments] = useState<Record<string, ChatAttachment>>({});
  const [uploadingAttachment, setUploadingAttachment] = useState(false);
  const attachmentUpload = useRef<AbortController | null>(null);
  const selectionVersion = useRef(0);
  const active = selection?.ownerId === user?.id ? selection?.id ?? null : null;
  const setActive = useCallback((id: string | null) => {
    selectionVersion.current += 1;
    attachmentUpload.current?.abort();
    attachmentUpload.current = null;
    setUploadingAttachment(false);
    setDraftAttachment(null);
    setSelection(id && user ? { id, ownerId: user.id } : null);
  }, [user]);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [events, setEvents] = useState<ToolEvent[]>([]);
  const [historyRevision, setHistoryRevision] = useState(0);
  const [health, setHealth] = useState<Health | null>(null);
  const [draft, setDraft] = useState('');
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
    attachmentUpload.current?.abort();
    attachmentUpload.current = null;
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
      if (pending.current === request) { pending.current = null; setBusy(false); setProgress(''); }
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
    setAttachments({});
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

  async function attachFile(file: File) {
    if (!user || busy || attachmentUpload.current) return;
    if (file.size > 5 * 1024 * 1024) {
      setError('Choose an attachment up to 5 MB.');
      return;
    }
    const controller = new AbortController();
    attachmentUpload.current = controller;
    setUploadingAttachment(true);
    setError(null);
    const body = new FormData();
    body.append('file', file);
    try {
      const metadata = await apiRequest<ChatAttachment & { status: string; status_reason?: string }>('/documents', user, {
        method: 'POST', body, signal: controller.signal,
      });
      if (metadata.status !== 'ready') {
        throw new Error(metadata.status_reason === 'NO_TEXT' ? 'This scanned file has no readable text. Upload a text PDF, TXT or Markdown file.' : 'The file could not be prepared for questions. Check My documents for its status.');
      }
      if (!controller.signal.aborted) setDraftAttachment(metadata);
    } catch (err) {
      if (!controller.signal.aborted) setError((err as Error).message);
    } finally {
      if (attachmentUpload.current === controller) {
        attachmentUpload.current = null;
        setUploadingAttachment(false);
      }
    }
  }

  async function sendMessage(value = draft, fresh = false, attachment?: ChatAttachment) {
    if (!user || busy || pending.current || !value.trim()) return;
    const content = value.trim();
    const request = { controller: new AbortController(), stopping: false, runId: undefined as string | undefined };
    pending.current = request;
    setBusy(true);
    setDraft('');
    setError(null);
    try {
      let id = fresh ? null : active;
      if (!id) {
        const created = await api.createConversation(user, content.slice(0, 55));
        id = created.id;
        setActive(created.id);
      }
      if (request.controller.signal.aborted || pending.current !== request) return;
      // Render local user intent promptly; authoritative history is reloaded after completion.
      const pendingId = 'pending-' + Date.now();
      if (attachment) setAttachments(previous => ({ ...previous, [pendingId]: attachment }));
      setMessages(previous => [...(fresh ? [] : previous), {
        id: pendingId, conversation_id: id!, role: 'user', content, created_at: new Date().toISOString(),
      }]);
      const response = health?.agent_mode === 'service' || (user.role && user.role !== 'customer')
        ? await streamMessage(user, id, content, defenseProfile, setProgress, {
          documentId: attachment?.id,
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
      if (attachment) {
        const replyIndex = chat.findIndex(message => message.id === response.message.id);
        const sent = chat[replyIndex - 1];
        setAttachments(({ [pendingId]: _, ...previous }) =>
          sent?.role === 'user' && sent.content === content ? { ...previous, [sent.id]: attachment } : previous);
      }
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
    events,
    health,
    draft,
    setDraft,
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
    draftAttachment,
    attachments,
    uploadingAttachment,
    attachFile,
    removeAttachment: () => setDraftAttachment(null),
    sendDraft: () => {
      if (attachmentUpload.current || pending.current || busy || !draft.trim()) return;
      setDraftAttachment(null);
      void sendMessage(draft, false, draftAttachment ?? undefined);
    },
    askNew: (text: string) => sendMessage(text, true),
  };
}
