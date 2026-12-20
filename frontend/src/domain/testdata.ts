import demo from '../../../shared/demo-data.json';
import vectors from '../../../shared/hash-vectors.json';

export { demo, vectors };

export function base64ToBytes(b64: string): Uint8Array<ArrayBuffer> {
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

const inlinePhotos = import.meta.glob<string>('../../../shared/demo-photos/*.jpg', {
  query: '?inline',
  import: 'default',
  eager: true,
});

/** Bytes de una foto demo a partir de su ruta relativa a shared/ (p. ej. demo-photos/x.jpg). */
export function demoPhotoBytes(file: string): Uint8Array<ArrayBuffer> {
  const dataUrl = inlinePhotos[`../../../shared/${file}`];
  if (!dataUrl) throw new Error(`No se encuentra la foto demo ${file}`);
  const prefix = 'data:image/jpeg;base64,';
  if (!dataUrl.startsWith(prefix)) throw new Error(`La foto ${file} no se ha cargado como data URL JPEG`);
  return base64ToBytes(dataUrl.slice(prefix.length));
}
