import { CanonicalError, FORMAT_VERSION, canonicalBytes, normalizeText, utf8 } from './canonical.ts';
import { concatBytes, fromHex, sha256Hex, toHex } from './hash.ts';

const STATE_PREFIX = utf8('fianzaguard:state:v1\n');
const ROOT_PREFIX = utf8('fianzaguard:root:v1\n');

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
export function rootHash(
  inspectionId: string,
  eventCount: number,
  lastEventHash: string,
  photos: readonly (readonly [string, string])[],
): Promise<string> {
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

export async function rootMac(sealKey: string, root: string): Promise<string> {
  if (!/^[\x20-\x7e]*$/.test(root)) throw new CanonicalError('la raíz debe ser ASCII');
  const key = await crypto.subtle.importKey('raw', utf8(sealKey), { name: 'HMAC', hash: 'SHA-256' }, false, [
    'sign',
  ]);
  return toHex(new Uint8Array(await crypto.subtle.sign('HMAC', key, utf8(root))));
}

/** §3: compromiso del nombre del firmante con un nonce de 16 bytes. */
export function nameCommit(nonceHex: string, fullName: string): Promise<string> {
  return sha256Hex(concatBytes(fromHex(nonceHex), utf8(normalizeText(fullName))));
}
