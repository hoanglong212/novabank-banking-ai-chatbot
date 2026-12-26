type Source = HTMLVideoElement | ImageBitmap;
type NativeDetector = { detect(source: Source): Promise<{ rawValue: string }[]> };
type NativeConstructor = { new(options: { formats: string[] }): NativeDetector; getSupportedFormats(): Promise<string[]> };

export async function createQrReader(preferNative = true) {
  let native: NativeDetector | undefined;
  const Constructor = (window as unknown as { BarcodeDetector?: NativeConstructor }).BarcodeDetector;
  if (preferNative && Constructor) {
    try { if ((await Constructor.getSupportedFormats()).includes('qr_code')) native = new Constructor({ formats: ['qr_code'] }); } catch { /* Use the portable decoder. */ }
  }
  const canvas = document.createElement('canvas');
  const context = canvas.getContext('2d', { willReadFrequently: true });
  if (!context) throw new Error('This browser cannot read images.');
  let decode = native ? undefined : (await import('jsqr')).default;
  return async (source: Source): Promise<string | null> => {
    if (native) {
      const matches = await native.detect(source).catch(() => []);
      if (matches.length > 1) throw new Error('Several QR codes are visible. Crop the image to one code.');
      if (matches.length === 1 && matches[0].rawValue) return matches[0].rawValue;
    }
    decode ??= (await import('jsqr')).default;
    const width = 'videoWidth' in source ? source.videoWidth : source.width;
    const height = 'videoHeight' in source ? source.videoHeight : source.height;
    if (!width || !height) return null;
    const scale = Math.min(1, 1600 / Math.max(width, height));
    canvas.width = Math.max(1, Math.round(width * scale)); canvas.height = Math.max(1, Math.round(height * scale));
    context.drawImage(source, 0, 0, canvas.width, canvas.height);
    const pixels = context.getImageData(0, 0, canvas.width, canvas.height);
    const first = decode(pixels.data, pixels.width, pixels.height, { inversionAttempts: 'attemptBoth' });
    if (!first) return null;
    // Search the rest of the image, including for a second copy of the same payload.
    const { topLeftCorner, topRightCorner, bottomRightCorner, bottomLeftCorner } = first.location;
    context.fillStyle = 'white';
    context.beginPath();
    context.moveTo(topLeftCorner.x, topLeftCorner.y);
    for (const corner of [topRightCorner, bottomRightCorner, bottomLeftCorner]) context.lineTo(corner.x, corner.y);
    context.closePath();
    context.fill();
    const remaining = context.getImageData(0, 0, canvas.width, canvas.height);
    if (decode(remaining.data, remaining.width, remaining.height, { inversionAttempts: 'attemptBoth' })) {
      throw new Error('Several QR codes are visible. Crop the image to one code.');
    }
    return first.data;
  };
}

export async function readQrFile(file: File) {
  if (!['image/png', 'image/jpeg', 'image/webp'].includes(file.type)) throw new Error('Choose a NovaBank QR image (PNG, JPG or WebP).');
  if (file.size > 8 * 1024 * 1024) throw new Error('Choose an image smaller than 8 MB.');
  const bitmap = await createImageBitmap(file).catch(() => { throw new Error('Choose a valid PNG, JPG or WebP image.'); });
  try {
    if (bitmap.width * bitmap.height > 24_000_000) throw new Error('Choose an image under 24 megapixels.');
    const read = await createQrReader(true);
    const payload = await read(bitmap);
    if (!payload) throw new Error('No readable QR code was found. Choose a clear image containing the whole code.');
    return payload;
  } finally { bitmap.close(); }
}
