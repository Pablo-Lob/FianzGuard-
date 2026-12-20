export interface SanitizedImage {
  bytes: ArrayBuffer;
  mime: string;
  width: number;
  height: number;
}

export type Sanitizer = (bytes: ArrayBuffer, mime: string) => Promise<SanitizedImage>;

/** Tipo real por magic bytes: solo JPEG, PNG y WebP. */
export function sniffMime(bytes: ArrayBuffer): 'image/jpeg' | 'image/png' | 'image/webp' | null {
  const b = new Uint8Array(bytes.slice(0, 12));
  if (b[0] === 0xff && b[1] === 0xd8 && b[2] === 0xff) return 'image/jpeg';
  if (b[0] === 0x89 && b[1] === 0x50 && b[2] === 0x4e && b[3] === 0x47) return 'image/png';
  const ascii = String.fromCharCode(...b);
  if (ascii.startsWith('RIFF') && ascii.slice(8, 12) === 'WEBP') return 'image/webp';
  return null;
}

const MAX_SIDE = 2000;

/** Re-codifica con canvas: aplica la orientación y descarta EXIF y GPS. */
export const canvasSanitizer: Sanitizer = async (bytes, mime) => {
  const bitmap = await createImageBitmap(new Blob([bytes], { type: mime }), { imageOrientation: 'from-image' });
  const scale = Math.min(1, MAX_SIDE / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  const ctx = canvas.getContext('2d');
  if (!ctx) throw new Error('El navegador no permite procesar imágenes');
  ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close();
  const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.86));
  if (!blob) throw new Error('No se pudo codificar la imagen');
  return { bytes: await blob.arrayBuffer(), mime: 'image/jpeg', width: canvas.width, height: canvas.height };
};
