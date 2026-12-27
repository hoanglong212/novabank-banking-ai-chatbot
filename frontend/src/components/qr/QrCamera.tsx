import { useEffect, useRef, useState } from 'react';
import { Camera, CameraOff, ScanLine, LoaderCircle } from 'lucide-react';
import { createQrReader } from './qrReader';

export function QrCamera({ paused, onRead }: { paused: boolean; onRead: (payload: string) => Promise<void> }) {
  const [requested, setRequested] = useState(false);
  const [state, setState] = useState<'idle' | 'starting' | 'scanning' | 'error'>('idle');
  const [error, setError] = useState('');
  const video = useRef<HTMLVideoElement>(null);
  const read = useRef(onRead);
  read.current = onRead;

  useEffect(() => {
    if (paused) setRequested(false);
  }, [paused]);

  useEffect(() => {
    if (!requested || paused) return;
    let cancelled = false, stream: MediaStream | undefined, timer: ReturnType<typeof setTimeout> | undefined;
    function stop() { stream?.getTracks().forEach(track => track.stop()); if (timer) clearTimeout(timer); }
    setState('starting'); setError('');
    void (async () => {
      if (!navigator.mediaDevices?.getUserMedia) throw new Error('Camera access requires a secure connection.');
      const detect = await createQrReader();
      if (cancelled) return;
      stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: 'environment' }, width: { ideal: 1280 } }, audio: false });
      if (cancelled) { stop(); return; }
      const target = video.current;
      if (!target) { stop(); return; }
      target.srcObject = stream;
      await target.play();
      if (cancelled) { stop(); return; }
      setState('scanning');
      async function scan() {
        if (cancelled || !target) return;
        try {
          const value = await detect(target);
          if (cancelled) return;
          if (value) { stop(); setRequested(false); setState('idle'); await read.current(value); return; }
          timer = setTimeout(() => void scan(), 240);
        } catch {
          if (!cancelled) { stop(); setState('error'); setError('The camera could not read the image. Try again or upload it.'); }
        }
      }
      await scan();
    })().catch((reason: unknown) => {
      stop();
      if (cancelled) return;
      const failure = reason as Error;
      setState('error');
      setError(failure.name === 'NotAllowedError' ? 'Allow camera access in your browser and try again.'
        : failure.name === 'NotFoundError' ? 'No camera was found. Upload a QR image.'
          : failure.name === 'NotReadableError' ? 'Close the other app using the camera and try again.' : failure.message);
    });
    const hide = () => { if (document.hidden) { stop(); setRequested(false); setState('idle'); } };
    document.addEventListener('visibilitychange', hide);
    return () => { cancelled = true; stop(); document.removeEventListener('visibilitychange', hide); if (video.current) video.current.srcObject = null; };
  }, [requested, paused]);

  const active = requested && !paused && state === 'scanning';
  const starting = requested && !paused && state === 'starting';
  return <section className={`qr-camera${active ? ' is-live' : ''}`} aria-label="Scan QR code">
    <div className="qr-camera-top"><span className="qr-live-status"><i />{active ? 'CAMERA ON' : 'SCAN QR'}</span><ScanLine size={19} aria-hidden="true" /></div>
    <video ref={video} className="qr-camera-video" muted playsInline aria-label="Camera preview" hidden={!active} />
    <div className="qr-scan-target" aria-hidden="true"><i /><i /><i /><i />{active ? <span className="qr-scan-beam" /> : <ScanLine className="qr-camera-symbol" strokeWidth={1} />}</div>
    <div className="qr-camera-content">
      {active ? <><p role="status">Place one QR code inside the frame</p><button className="qr-camera-button is-quiet" onClick={() => { setRequested(false); setState('idle'); }}><CameraOff size={17} />Turn camera off</button></>
        : <><p>{starting ? 'Opening camera…' : 'Place the code inside the frame to begin'}</p><button className="qr-camera-button" disabled={starting || paused} onClick={() => { setRequested(false); setState('idle'); requestAnimationFrame(() => setRequested(true)); }}>
          {starting ? <LoaderCircle className="qr-spin" size={18} /> : <Camera size={18} />}{starting ? 'Connecting' : state === 'error' ? 'Retry camera' : 'Turn camera on'}</button></>}
    </div>
    {error && !paused && <p className="qr-camera-error" role="alert">{error}</p>}
  </section>;
}
