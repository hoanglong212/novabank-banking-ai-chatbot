import { useEffect, useId, useRef, useState, type DragEvent } from 'react';
import { Check, CheckCircle2, ChevronDown, FileText, LoaderCircle, MessageCircle, RefreshCw, Search, ShieldAlert, ShieldCheck, Trash2, UploadCloud, X } from 'lucide-react';
import { request } from '../../api';
import type { DemoUser, DocumentReference } from '../../types';
import { Field } from './shared';
import { ConfirmRemove, ServiceHeading } from './ServiceUi';
import '../../styles/documents.css';

type Document = {
  id: string; filename_display: string; size_bytes: number;
  status: 'processing' | 'ready' | 'quarantined' | 'scan_failed' | 'rejected';
  status_reason: string | null;
};
const labels = { processing:'Processing', ready:'Ready', quarantined:'Unavailable for chat', scan_failed:'Check interrupted', rejected:'Not supported' };
const reasons: Record<string,string> = {
  SOURCE_INJECTION:'This file contains instructions aimed at the assistant and cannot be used in chat.',
  SOURCE_GUARD_UNAVAILABLE:'The safety check is unavailable. Upload the same file again to retry.',
  DOCUMENT_PROCESSING_UNAVAILABLE:'Processing could not finish. Upload this file again to retry.',
  DOCUMENT_EMBEDDING_UNAVAILABLE:'The safety check finished, but the search index was unavailable. Try this upload again when the indexing service is ready.',
  FILE_TOO_LARGE:'Choose a file up to 5 MB.', TOO_MANY_PAGES:'Choose a PDF with up to 50 pages.',
  TOO_MANY_CHUNKS:'This file is too long. Upload a shorter version.', ENCRYPTED_PDF:'Remove the PDF password before uploading.',
  INVALID_PDF:'This PDF could not be read.', NO_TEXT:'No readable text was found. Scanned PDFs are not supported.',
  UNSUPPORTED_FILE:'Choose a text-based PDF, TXT or Markdown file.',
};
const reference = (doc: Document): DocumentReference => ({ id:doc.id, name:doc.filename_display });
const size = (bytes: number) => bytes >= 1024*1024 ? (bytes/(1024*1024)).toFixed(1)+' MB' : Math.max(1,Math.ceil(bytes/1024))+' KB';

export function Documents({ user, onAsk, onSelect, onRemoved, selectedId, embedded, initialFile }: {
  user:DemoUser; onAsk:(doc:DocumentReference, question:string)=>void;
  onSelect?:(doc:DocumentReference)=>void; onRemoved?:(id:string)=>void; selectedId?:string;
  embedded?:boolean; initialFile?:File|null;
}) {
  const [items,setItems]=useState<Document[]>([]), [loading,setLoading]=useState(true);
  const [error,setError]=useState(''), [notice,setNotice]=useState('');
  const [listError,setListError]=useState('');
  const [noticeReady,setNoticeReady]=useState(false);
  const [busy,setBusy]=useState(false), [dragging,setDragging]=useState(false);
  const [file,setFile]=useState<File|null>(null), [removing,setRemoving]=useState<Document|null>(null);
  const [revision,setRevision]=useState(0), [filter,setFilter]=useState('');
  const [questions,setQuestions]=useState<Record<string,string>>({});
  const [previews,setPreviews]=useState<Record<string,string>>({}), [previewId,setPreviewId]=useState<string|null>(null);
  const [previewBusy,setPreviewBusy]=useState<string|null>(null);
  const input=useRef<HTMLInputElement>(null); const inputId=useId();
  const previewRequest=useRef<AbortController|null>(null);
  useEffect(()=>()=>previewRequest.current?.abort(),[]);
  function selectFile(next:File|null) {
    setError(''); setNotice(''); setFile(null);
    if (!next) return;
    if (!/\.(pdf|txt|md)$/i.test(next.name)) { setError('Choose a text-based PDF, TXT or Markdown file.'); return; }
    if (next.size>5*1024*1024) { setError('Choose a file up to 5 MB.'); return; }
    if (!next.size) { setError('This file is empty. Choose a file with readable text.'); return; }
    setFile(next);
  }
  useEffect(()=>selectFile(initialFile??null),[initialFile]);
  useEffect(()=>{
    const controller=new AbortController(); setLoading(true);
    request<{items:Document[]}>('/documents',user,{signal:controller.signal})
      .then(result=>{setItems(result.items);setListError('');})
      .catch(()=>{ if (!controller.signal.aborted) setListError('Could not load your documents. Refresh the list to retry.'); })
      .finally(()=>{ if (!controller.signal.aborted) setLoading(false); });
    return ()=>controller.abort();
  },[user,revision]);
  useEffect(()=>{
    if (!items.some(doc=>doc.status==='processing')) return;
    const timer=window.setInterval(()=>setRevision(n=>n+1),3000);
    return ()=>window.clearInterval(timer);
  },[items]);
  async function upload() {
    if (!file||busy) return;
    setBusy(true); setError(''); setNotice('');
    const body=new FormData(); body.append('file',file);
    try {
      const doc=await request<Document>('/documents',user,{method:'POST',body});
      setNoticeReady(doc.status==='ready');
      setFile(null); if (input.current) input.current.value='';
      setNotice(doc.status==='ready' ? doc.filename_display+' is ready. Select Use in chat to ask about it.' : reasons[doc.status_reason??'']??'Your file was received and is being checked.');
      setRevision(n=>n+1);
    } catch(e) {
      const reason=e instanceof Error?e.message:'';
      setError(reason==='DOCUMENT_LIMIT'?'You can keep up to 20 documents. Remove one before uploading.':reason==='UPLOAD_RATE_LIMIT'?'Too many uploads. Wait a few minutes before retrying.':reasons[reason]??'Upload could not finish. Your file is still selected. Refresh the list before retrying.');
    } finally { setBusy(false); }
  }
  async function remove() {
    if (!removing||busy) return;
    setBusy(true); setError('');
    try { await request('/documents/'+encodeURIComponent(removing.id),user,{method:'DELETE'}); onRemoved?.(removing.id); setRemoving(null); setRevision(n=>n+1); }
    catch { setError('Could not remove this document. Please try again.'); }
    finally { setBusy(false); }
  }
  async function preview(doc:Document) {
    previewRequest.current?.abort();
    previewRequest.current=null; setPreviewBusy(null);
    if (previewId===doc.id) { setPreviewId(null); return; }
    if (previews[doc.id]!==undefined) { setPreviewId(doc.id); return; }
    const controller=new AbortController(); previewRequest.current=controller;
    setPreviewBusy(doc.id); setError('');
    try { const detail=await request<{preview?:string}>('/documents/'+encodeURIComponent(doc.id),user,{signal:controller.signal}); if(!controller.signal.aborted){setPreviews(values=>({...values,[doc.id]:detail.preview??'No preview available.'}));setPreviewId(doc.id);} }
    catch { if(!controller.signal.aborted)setError('Could not load the preview. The file may have been removed. Refresh the list.'); }
    finally { if(previewRequest.current===controller){previewRequest.current=null;setPreviewBusy(null);} }
  }
  function drop(event:DragEvent) {
    if (!event.dataTransfer.types.includes('Files')) return;
    event.preventDefault(); event.stopPropagation(); setDragging(false);
    if (busy) return;
    if (event.dataTransfer.files.length!==1) { setFile(null); setError('Choose one document at a time.'); return; }
    selectFile(event.dataTransfer.files[0]);
  }
  const shown=items.filter(doc=>doc.filename_display.toLowerCase().includes(filter.toLowerCase()));
  return <div className={embedded?'document-library':'page document-library'}>
    {!embedded&&<ServiceHeading eyebrow="YOUR RECORDS" title="My documents">Upload a file to ask Nova about its contents.</ServiceHeading>}
    <section className="document-upload" aria-label="Document upload">
      <div className="document-upload-heading"><span className="document-upload-icon"><UploadCloud size={22} aria-hidden="true" /></span><div><h3>Add a document</h3><p>PDF with text, TXT or Markdown · Up to 5 MB</p></div></div>
      <div className={`document-dropzone ${dragging?'is-dragging':''}`} onDrop={drop} onDragOver={event=>{if(event.dataTransfer.types.includes('Files')){event.preventDefault();setDragging(!busy);}}} onDragLeave={event=>{if(!(event.relatedTarget instanceof Node&&event.currentTarget.contains(event.relatedTarget)))setDragging(false);}}>
        <input id={inputId} ref={input} className="document-file-input" type="file" aria-label="Choose a document" accept=".pdf,.txt,.md" disabled={busy} onChange={event=>selectFile(event.target.files?.[0]??null)} />
        <label htmlFor={inputId}><UploadCloud size={27} aria-hidden="true" /><strong>{dragging?'Drop your document here':'Drop a file here, or browse'}</strong><span>One file at a time · PDFs up to 50 pages</span></label>
      </div>
      {file&&<div className="document-selected"><FileText size={22} aria-hidden="true" /><div><strong>{file.name}</strong><small>{size(file.size)} · Ready to upload</small></div><button className="icon-button" aria-label="Remove selected file" disabled={busy} onClick={()=>{setFile(null);if(input.current)input.current.value='';}}><X size={16} /></button></div>}
      <div className="document-upload-footer"><p><ShieldCheck size={15} aria-hidden="true" />Only ready files can be used in chat.</p><button className="primary-button" disabled={!file||busy} onClick={()=>void upload()}>{busy?<LoaderCircle size={16} className="document-spinner" aria-hidden="true" />:<UploadCloud size={16} aria-hidden="true" />}{busy&&!removing?'Sending & checking…':'Upload document'}</button></div>
      {busy&&!removing&&<div role="status" className="document-progress"><LoaderCircle size={16} className="document-spinner" aria-hidden="true" /><span>Sending your file, checking its contents and preparing search. Keep this panel open until it finishes.</span></div>}
    </section>
    {(error||listError)&&<div role="alert" className="document-error">{error||listError}<button className="link-button" onClick={()=>setRevision(n=>n+1)}>Refresh list</button></div>}
    {notice&&<p role="status" className={'document-notice '+(noticeReady?'is-ready':'is-unavailable')}>{noticeReady?<CheckCircle2 size={17} aria-hidden="true" />:<ShieldAlert size={17} aria-hidden="true" />}{notice}</p>}
    <section className="document-collection" aria-label="Your documents">
      <header className="document-collection-head"><h3>Your documents <span>{items.length}/20</span></h3><button className="icon-button" aria-label="Refresh documents" onClick={()=>setRevision(n=>n+1)}><RefreshCw size={16} /></button></header>
      {items.length>3&&<div className="document-filter"><Search size={16} aria-hidden="true" /><input aria-label="Search documents" placeholder="Find a file by name" value={filter} onChange={e=>setFilter(e.target.value)} /></div>}
      {loading&&<p role="status" className="muted small">Updating your documents…</p>}
      {!loading&&!shown.length&&<div className="document-empty"><FileText size={30} aria-hidden="true" /><strong>{items.length?'No matching files':'No documents yet'}</strong><p>{items.length?'Try a different filename.':'Your uploaded files will appear here. When a file is ready, select it to start a conversation.'}</p></div>}
      <div className="document-cards">{shown.map(doc=><article className={`document-card document-${doc.status}`} key={doc.id}>
        <header><span className="document-file-icon"><FileText size={20} aria-hidden="true" /></span><div><h3>{doc.filename_display}</h3><small>{size(doc.size_bytes)}{selectedId===doc.id?' · Selected in this chat':''}</small></div><span className="document-status">{doc.status==='ready'&&<Check size={12} aria-hidden="true" />}{labels[doc.status]}</span></header>
        {doc.status!=='ready'&&<p className="document-status-note">{doc.status==='processing'?'Checking this file. The list updates automatically.':reasons[doc.status_reason??'']??'This document could not be prepared for chat.'}</p>}
        {doc.status==='ready'&&<>
          <div className="document-card-actions"><button className="secondary-button" disabled={busy} onClick={()=>onSelect?onSelect(reference(doc)):onAsk(reference(doc),'Summarize this document.')}><MessageCircle size={15} aria-hidden="true" />Use in chat</button><button className="link-button" aria-label={'Preview '+doc.filename_display} aria-expanded={previewId===doc.id} disabled={previewBusy===doc.id} onClick={()=>void preview(doc)}>{previewBusy===doc.id?'Loading…':'Preview'}<ChevronDown size={14} aria-hidden="true" /></button></div>
          {previewId===doc.id&&<div className="document-preview-wrap"><small>Text preview (excerpt). Questions use the indexed document.</small><p className="document-preview" aria-label={'Preview of '+doc.filename_display}>{previews[doc.id]}</p></div>}
          <form className="document-question" onSubmit={event=>{event.preventDefault();onAsk(reference(doc),questions[doc.id]?.trim()||'Summarize this document.');}}><Field label="Ask Nova"><input aria-label={'Question about '+doc.filename_display} maxLength={900} placeholder="Ask a question, or leave blank for a summary" value={questions[doc.id]??''} onChange={e=>setQuestions(values=>({...values,[doc.id]:e.target.value}))} /></Field><button className="link-button" type="submit" disabled={busy}>Ask about document</button></form>
        </>}
        <button className="link-button document-delete" aria-label={'Delete '+doc.filename_display} disabled={busy} onClick={()=>setRemoving(doc)}><Trash2 size={13} aria-hidden="true" />Delete</button>
      </article>)}</div>
    </section>
    <ConfirmRemove title="Remove document?" open={!!removing} close={()=>{if(!busy)setRemoving(null);}} busy={busy} action={()=>void remove()}><p>Remove <strong>{removing?.filename_display}</strong>? Nova will no longer be able to read it. Previous chat answers remain.</p></ConfirmRemove>
  </div>;
}
