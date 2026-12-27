import { useEffect, useRef, useState, type DragEvent } from 'react';
import { FolderOpen, ImagePlus, Paperclip, ShieldCheck, X } from 'lucide-react';

import type { useBankingChat } from '../../hooks/useBankingChat';
import type { TransferStart } from '../../types';
import { Topbar } from '../layout/Topbar';
import { ToolActivity } from '../insights/ToolActivity';
import { Documents } from '../explore/Documents';
import { decodeQrImage, slipFromCode, toTransfer } from '../qr/QrStudio';
import { QrReviewSheet } from '../qr/QrReviewSheet';
import type { QrDecodeResult } from '../qr/QrSafetyNotice';
import { Sheet } from '../ui/Sheet';
import { Composer } from './Composer';
import { ConversationList } from './ConversationList';
import { MessageThread } from './MessageThread';
import { Welcome } from './Welcome';
import { AgentActivity } from './AgentActivity';

// One chat column; history and the security log open as drawers instead of permanent side panels.
export function Assistant({ chat, pay }: { chat: ReturnType<typeof useBankingChat>; pay: (start: TransferStart) => void }) {
  const [panel, setPanel] = useState<'history' | 'log' | 'documents' | null>(null);
  const [documentFile, setDocumentFile] = useState<File | null>(null);
  const [decodedQr, setDecodedQr] = useState<QrDecodeResult | null>(null);
  const [readingQr, setReadingQr] = useState(false);
  const [dragging, setDragging] = useState(false);
  const qrInput = useRef<HTMLInputElement>(null);
  const attachmentInput = useRef<HTMLInputElement>(null);
  const canPay = !chat.user.role || chat.user.role === 'customer';
  const openTransfer = (draftId: string) => pay({ draftId });
  const innerRef = useRef<HTMLDivElement>(null);
  const hasMessages = useRef(false);
  hasMessages.current = chat.messages.length > 0;
  // Proposals and run details load after the messages; keep the latest reply in view unless the reader scrolled up.
  useEffect(() => {
    const scroller = chat.scrollerRef.current, inner = innerRef.current;
    if (!scroller || !inner) return;
    let pinned = true, last = 0;
    const onScroll = () => {
      pinned = scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight < 80 || scroller.scrollTop > last;
      last = scroller.scrollTop;
    };
    const observer = new ResizeObserver(() => { if (pinned && hasMessages.current) scroller.scrollTop = scroller.scrollHeight; });
    scroller.addEventListener('scroll', onScroll, { passive: true });
    observer.observe(inner);
    return () => { observer.disconnect(); scroller.removeEventListener('scroll', onScroll); };
  }, [chat.scrollerRef]);

  function openDocuments(file: File | null) {
    setDocumentFile(file);
    setPanel('documents');
  }

  async function readQr(file?: File) {
    if (!file || !canPay || chat.busy || readingQr) return;
    setReadingQr(true);
    chat.setError(null);
    try {
      const decoded = await decodeQrImage(chat.user, file);
      const slip = await slipFromCode(chat.user, decoded);
      if (slip) pay(slip);
      else setDecodedQr(decoded);
    } catch (err) {
      chat.setError(err instanceof Error ? err.message : 'Could not read the QR image.');
    } finally {
      setReadingQr(false);
    }
  }

  function drop(event: DragEvent<HTMLElement>) {
    if (!event.dataTransfer.types.includes('Files')) return;
    event.preventDefault();
    event.stopPropagation();
    setDragging(false);
    if (chat.busy || readingQr) return;
    const [file] = event.dataTransfer.files;
    if (!file || event.dataTransfer.files.length !== 1) {
      chat.setError('Drop one file at a time.');
    } else if (/\.(pdf|txt|md)$/i.test(file.name)) {
      openDocuments(file);
    } else if (canPay && ['image/png', 'image/jpeg', 'image/webp'].includes(file.type)) {
      void readQr(file);
    } else {
      chat.setError(canPay ? 'Choose a PDF, TXT, Markdown or NovaBank QR image.' : 'Choose a PDF, TXT or Markdown file.');
    }
  }

  return (
    <div className="assistant">
      <Topbar
        title={chat.messages.length > 0 && chat.activeTitle ? chat.activeTitle : 'Nova assistant'}
        health={chat.health}
        busy={chat.busy}
        openHistory={() => setPanel('history')}
        openLog={() => setPanel('log')}
        startConversation={chat.startConversation}
        safeguards={chat.health?.agent_mode === 'service' ? (chat.defenseProfile === 'defended' ? 'Defended' : 'Baseline') : undefined}
      />
      <section className="chat-column" aria-label="Chat with Nova" onDrop={drop}
        onDragOver={event => {
          if (!event.dataTransfer.types.includes('Files')) return;
          event.preventDefault();
          event.dataTransfer.dropEffect = chat.busy || readingQr ? 'none' : 'copy';
          setDragging(!chat.busy && !readingQr);
        }}
        onDragLeave={event => {
          const next = event.relatedTarget;
          if (!(next instanceof Node && event.currentTarget.contains(next))) setDragging(false);
        }}>
        <div className="messages-scroller" ref={chat.scrollerRef}>
          <div className="messages-inner" ref={innerRef}>
            {chat.user.role && chat.user.role !== 'customer' && <p className="staff-note"><ShieldCheck size={16} aria-hidden="true" />{chat.user.role === 'admin' ? 'Admin assistant · reports, ticket replies, and account, customer and settings changes. Nothing runs until you approve it here.' : chat.user.role === 'support' ? 'Support assistant · reads tickets and drafts replies or status changes. Nothing is sent until you approve it here.' : 'Staff assistant · read-only reports within your role. No payment or account changes.'}</p>}
            {chat.messages.length === 0 && (!chat.user.role || chat.user.role === 'customer') ? (
              <Welcome user={chat.user} busy={chat.busy} pickSuggestion={chat.pickSuggestion} />
            ) : (
              <MessageThread messages={chat.messages} attachmentNames={chat.attachments} busy={chat.busy} openTransfer={openTransfer} />
            )}
            {chat.busy && chat.progress && <p role="status" className="muted small">{chat.progress}</p>}
            {readingQr && <p role="status" className="muted small">Reading QR image…</p>}
            {dragging && <p role="status" className="muted small">{canPay ? 'Drop a document or QR image here.' : 'Drop a document here.'}</p>}
            {chat.active && (!chat.user.role || chat.user.role === 'customer' || chat.user.role === 'admin' || chat.user.role === 'support') && <AgentActivity user={chat.user} conversationId={chat.active} revision={chat.messages.length} openTransfer={openTransfer} />}
            <div ref={chat.endRef} />
          </div>
        </div>
        <Composer
          user={chat.user}
          busy={chat.busy}
          draft={chat.draft}
          setDraft={chat.setDraft}
          error={chat.error}
          setError={chat.setError}
          hasMessages={chat.messages.length > 0}
          textareaRef={chat.textareaRef}
          sendMessage={chat.sendDraft}
          stopResponse={chat.stopResponse}
          pickSuggestion={chat.pickSuggestion}
          uploadingAttachment={chat.uploadingAttachment}
          attachmentPreview={chat.uploadingAttachment ? <p role="status">Uploading attachment…</p> :
            chat.draftAttachment && <div className="chat-attachment">
              <span>Attachment · <bdi>{chat.draftAttachment.filename_display}</bdi></span>
              <button type="button" className="icon-button" aria-label="Remove attachment" onClick={chat.removeAttachment}><X size={16} /></button>
            </div>}
          attachmentActions={<>
            <button type="button" className="icon-button" title="Attach QR image or PDF" aria-label="Attach QR image or PDF"
              disabled={chat.busy || chat.uploadingAttachment} onClick={() => attachmentInput.current?.click()}><Paperclip size={18} aria-hidden="true" /></button>
            <input ref={attachmentInput} tabIndex={-1} className="qr-file-input" type="file"
              accept=".pdf,.txt,.md,image/png,image/jpeg,image/webp" aria-label="Choose attachment"
              onChange={event => {
                const file = event.currentTarget.files?.[0];
                event.currentTarget.value = '';
                if (file?.type.startsWith('image/')) void readQr(file);
                else if (file) void chat.attachFile(file);
              }} />
            <button type="button" className="icon-button" title="Attach document" aria-label="Attach document"
              disabled={chat.busy || readingQr} onClick={() => openDocuments(null)}><FolderOpen size={18} aria-hidden="true" /></button>
            {canPay && <>
              <button type="button" className="icon-button" title="Upload QR image" aria-label="Upload QR image"
                disabled={chat.busy || readingQr} onClick={() => qrInput.current?.click()}><ImagePlus size={18} aria-hidden="true" /></button>
              <input ref={qrInput} tabIndex={-1} className="qr-file-input" type="file" accept="image/png,image/jpeg,image/webp"
                aria-label="Choose a QR image" disabled={chat.busy || readingQr}
                onChange={event => {
                  const file = event.currentTarget.files?.[0];
                  event.currentTarget.value = '';
                  void readQr(file);
                }} />
            </>}
          </>}
        />
      </section>

      <Sheet open={panel === 'documents'} onClose={() => setPanel(null)} title="My documents" side="right">
        <Documents user={chat.user} embedded initialFile={documentFile} ask={text => {
          setPanel(null);
          void chat.sendMessage(text);
        }} />
      </Sheet>
      <QrReviewSheet decoded={decodedQr} onClose={() => setDecodedQr(null)} onReview={value => {
        setDecodedQr(null);
        pay(toTransfer(value));
      }} />
      <Sheet open={panel === 'history'} onClose={() => setPanel(null)} title="Conversations" side="right">
        <ConversationList
          busy={chat.busy}
          conversations={chat.conversations}
          active={chat.active}
          open={id => { chat.setActive(id); setPanel(null); }}
          startConversation={() => { chat.startConversation(); setPanel(null); }}
          deleteConversation={chat.deleteConversation}
        />
      </Sheet>
      <Sheet open={panel === 'log'} onClose={() => setPanel(null)} title="Security log" side="right">
        {/* The server honours Baseline only for an admin in a lab environment; everyone else always runs Defended. */}
        {chat.health?.agent_mode === 'service' && chat.user.role === 'admin' && <section className="safeguard-panel">
          <h3>Assistant safeguards</h3>
          <div className="safeguard-switch" role="radiogroup" aria-label="Assistant safeguards">
            {([['defended', 'Defended', 'Input screening and output checks on'], ['baseline', 'Baseline', 'Model only; bank permissions still apply']] as const).map(([id, label, hint]) => (
              <button key={id} role="radio" aria-checked={chat.defenseProfile === id} disabled={chat.busy} onClick={() => chat.setDefenseProfile(id)}>
                <strong>{label}</strong><small>{hint}</small>
              </button>
            ))}
          </div>
        </section>}
        <p className="muted small sheet-intro">What Nova tried to do in this conversation, and whether the permission check allowed it.</p>
        <ToolActivity events={chat.events} />
      </Sheet>
    </div>
  );
}
