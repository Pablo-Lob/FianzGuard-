import { CanonicalError, FORMAT_VERSION, canonicalBytes, normalizeText, utf8 } from './canonical.ts';
import { concatBytes, fromHex, isHex64, sha256Hex, toHex } from './hash.ts';

const STATE_PREFIX = utf8('fianzaguard:state:v1\n');
const ROOT_PREFIX = utf8('fianzaguard:root:v1\n');
const SEAL_PREFIX = utf8('fianzaguard:seal:v1\n');

export interface StateElement {
  element_id: string;
  name: string;
  position: number;
  status: string | null;
  note: string;
  photo_ids: string[];
}

export interface StateRoom {
  room_id: string;
  name: string;
  position: number;
  elements: StateElement[];
}

const byPosition = <T extends { position: number }>(a: T, b: T): number => a.position - b.position;
const byCodeUnit = (a: string, b: string): number => (a < b ? -1 : a > b ? 1 : 0);

/** §4: resumen del estado de estancias y elementos. */
export function stateDigest(inspectionId: string, rooms: StateRoom[]): Promise<string> {
  const snapshot = {
    v: FORMAT_VERSION,
    inspection_id: inspectionId,
    rooms: [...rooms].sort(byPosition).map((r) => ({
      room_id: r.room_id,
      name: r.name,
      position: r.position,
      elements: [...r.elements].sort(byPosition).map((e) => ({
        element_id: e.element_id,
        name: e.name,
        position: e.position,
        status: e.status,
        note: e.note,
        photo_ids: [...e.photo_ids].sort(byCodeUnit),
      })),
    })),
  };
  return sha256Hex(concatBytes(STATE_PREFIX, canonicalBytes(snapshot)));
}

/** §5: photos = [photo_id, sha256_stored] de las fotos no retiradas, en cualquier orden. */
export async function rootHash(
  inspectionId: string,
  eventCount: number,
  lastEventHash: string,
  photos: readonly (readonly [string, string])[],
): Promise<string> {
  if (!isHex64(lastEventHash)) throw new CanonicalError('last_event_hash inválido');
  for (const [photoId, sha] of photos) {
    if (!isHex64(sha)) throw new CanonicalError(`sha256_stored inválido para la foto ${photoId}`);
  }
  const sorted = [...photos].sort((a, b) => byCodeUnit(a[0], b[0]) || byCodeUnit(a[1], b[1]));
  const payload = {
    v: FORMAT_VERSION,
    inspection_id: inspectionId,
    event_count: eventCount,
    last_event_hash: lastEventHash,
    photos: sorted.map(([pid, sha]) => [pid, sha]),
  };
  return sha256Hex(concatBytes(ROOT_PREFIX, canonicalBytes(payload)));
}

/** Lo que el HMAC del sello cubre además de la raíz. */
export interface SealedData {
  pdf_sha256: string;
  sealed_at: string;
  property: { address: string; reference: string; contract_start: string; deposit_cents: number };
}

export async function sealMac(sealKey: string, root: string, sealed: SealedData): Promise<string> {
  if (!sealKey) throw new Error('la clave del sello no puede estar vacía');
  if (!isHex64(root)) throw new CanonicalError('la raíz debe ser hexadecimal de 64 caracteres');
  const { address, reference, contract_start, deposit_cents } = sealed.property;
  const payload = {
    v: FORMAT_VERSION,
    root,
    pdf_sha256: sealed.pdf_sha256,
    sealed_at: sealed.sealed_at,
    property: { address, reference, contract_start, deposit_cents },
  };
  const key = await crypto.subtle.importKey('raw', utf8(sealKey), { name: 'HMAC', hash: 'SHA-256' }, false, [
    'sign',
  ]);
  const message = concatBytes(SEAL_PREFIX, canonicalBytes(payload));
  return toHex(new Uint8Array(await crypto.subtle.sign('HMAC', key, message as BufferSource)));
}

/** §3: compromiso del nombre del firmante con un nonce de 16 bytes. */
export async function nameCommit(nonceHex: string, fullName: string): Promise<string> {
  if (!/^[0-9a-fA-F]{32}$/.test(nonceHex)) throw new CanonicalError('el nonce debe ser hexadecimal de 16 bytes');
  return sha256Hex(concatBytes(fromHex(nonceHex), utf8(normalizeText(fullName))));
}
