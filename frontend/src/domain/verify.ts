// Verificación completa de una inspección sellada (hashing.md §6); mismos códigos que app/domain/verify.py.
// Sin E/S: quien llama aporta las filas guardadas y el SHA-256 de cada foto.
import type { VerifyProblem } from '../api/types.ts';
import { CanonicalError } from './canonical.ts';
import { verifyChain, type StoredEvent } from './chain.ts';
import { rootHash, rootMac, stateDigest, type StateRoom } from './seal.ts';

/** [photo_id, sha256_stored] */
export type PhotoPair = readonly [string, string];

export interface VerifyInput {
  inspectionId: string;
  chain: readonly StoredEvent[];
  rooms: StateRoom[];
  /** Fotos no retiradas según las tablas. */
  photos: readonly PhotoPair[];
  /** photo_id -> SHA-256 del fichero guardado (null o ausente si falta). */
  diskSha: Readonly<Record<string, string | null>>;
  sealRoot: string;
  sealMac: string;
  sealKey: string;
  qrRoot?: string | null;
}

/** Fotos añadidas y no retiradas según la cadena. */
export function livePhotos(chain: readonly StoredEvent[]): [string, string][] {
  const added = new Map<string, string>();
  for (const ev of chain) {
    if (ev.type === 'FOTO_ANADIDA') added.set(String(ev.data.photo_id), String(ev.data.sha256_stored));
    else if (ev.type === 'FOTO_RETIRADA') added.delete(String(ev.data.photo_id));
  }
  return [...added];
}

async function checkClosing(input: VerifyInput): Promise<VerifyProblem[]> {
  const { inspectionId, chain, rooms, photos } = input;
  const closing = chain[chain.length - 1];
  const data: unknown = closing?.data;
  if (closing?.type !== 'CERRADA' || typeof data !== 'object' || data === null || Array.isArray(data)) {
    return [{ code: 'CHAIN_BROKEN', detail: 'la cadena no termina en un evento CERRADA' }];
  }
  const { state_digest, photo_count } = data as Record<string, unknown>;
  const problems: VerifyProblem[] = [];
  const seq = chain.length;
  try {
    if ((await stateDigest(inspectionId, rooms)) !== state_digest) {
      problems.push({ code: 'STATE_DIGEST', detail: 'el estado de las tablas no coincide', seq });
    }
  } catch (error) {
    if (!(error instanceof CanonicalError)) throw error;
    problems.push({ code: 'STATE_DIGEST', detail: `estado no canónico: ${error.message}`, seq });
  }
  if (photo_count !== photos.length) {
    problems.push({ code: 'PHOTO_COUNT', detail: `CERRADA indica ${String(photo_count)} fotos`, seq });
  }
  return problems;
}

function checkPhotos(photos: readonly PhotoPair[], diskSha: VerifyInput['diskSha']): VerifyProblem[] {
  const problems: VerifyProblem[] = [];
  for (const [photo_id, expected] of photos) {
    const actual = diskSha[photo_id] ?? null;
    if (actual === null) problems.push({ code: 'PHOTO_MISSING', detail: 'el fichero no está', photo_id });
    else if (actual !== expected) {
      problems.push({ code: 'PHOTO_HASH', detail: 'el SHA-256 guardado no coincide', photo_id });
    }
  }
  return problems;
}

/** Pasos 1-4 de la verificación. Lista vacía = íntegra. */
export async function verifyInspection(input: VerifyInput): Promise<VerifyProblem[]> {
  const { inspectionId, chain, photos, sealRoot, sealMac, sealKey, qrRoot = null } = input;
  const problems = [
    ...(await verifyChain(inspectionId, chain)),
    ...(await checkClosing(input)),
    ...checkPhotos(photos, input.diskSha),
  ];

  let root: string | null = null;
  try {
    root = await rootHash(inspectionId, chain.length, chain[chain.length - 1]?.hash ?? '', photos);
    if (root !== sealRoot) {
      problems.push({ code: 'ROOT_MISMATCH', detail: 'la raíz recalculada no coincide con el sello' });
    }
  } catch (error) {
    if (!(error instanceof CanonicalError)) throw error;
    problems.push({ code: 'ROOT_MISMATCH', detail: `no se puede recalcular la raíz: ${error.message}` });
  }
  try {
    if ((await rootMac(sealKey, sealRoot)) !== sealMac) {
      problems.push({ code: 'MAC_INVALID', detail: 'el HMAC del sello no es válido' });
    }
  } catch (error) {
    if (!(error instanceof CanonicalError)) throw error;
    problems.push({ code: 'MAC_INVALID', detail: `raíz del sello no válida: ${error.message}` });
  }
  if (qrRoot !== null && qrRoot !== (root ?? sealRoot)) {
    problems.push({ code: 'QR_ROOT_MISMATCH', detail: 'la raíz del QR no coincide' });
  }
  return problems;
}
