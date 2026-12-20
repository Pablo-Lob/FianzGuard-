import data from '../../../../shared/demo-data.json';
import type { StoredEvent } from '../../domain/chain.ts';

const photoFiles = import.meta.glob<string>('../../../../shared/demo-photos/*.png', {
  query: '?inline',
  import: 'default',
  eager: true,
});

export const SEED = data;
export const SEED_ENTRY_ID = data.inspections.find((i) => i.kind === 'ENTRADA')?.id ?? '';
export const SEAL_KEY = data.seal_key_demo;

export function seedEvents(index: number): StoredEvent[] {
  return structuredClone(data.inspections[index]?.events ?? []) as unknown as StoredEvent[];
}

export function seedPhotoBytes(file: string): ArrayBuffer {
  const entry = Object.entries(photoFiles).find(([path]) => path.endsWith(file));
  const base64 = entry?.[1].split(',')[1];
  if (!base64) throw new Error(`Falta la foto de ejemplo ${file}`);
  return base64ToBytes(base64);
}

export function base64ToBytes(base64: string): ArrayBuffer {
  const bin = atob(base64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out.buffer;
}
