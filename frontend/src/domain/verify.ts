// Verificación completa de una inspección sellada (hashing.md §6); mismos códigos que app/domain/verify.py.
// Sin E/S: quien llama aporta las filas guardadas y el SHA-256 de cada foto.
import type { VerifyProblem } from '../api/types.ts';
import { CanonicalError, canonicalize } from './canonical.ts';
import { verifyChain, type StoredEvent } from './chain.ts';
import { nameCommit, rootHash, sealMac, stateDigest, type SealedData, type StateRoom } from './seal.ts';

const PHOTO_FIELDS = ['sha256_original', 'width', 'height', 'size_bytes', 'mime'] as const;

/** [photo_id, sha256_stored] */
export type PhotoPair = readonly [string, string];

/** Filas que se muestran y no entran en el state_digest. */
export interface Records {
  property_id: string;
  kind: string;
  photos: {
    photo_id: string;
    sha256_original: string;
    width: number;
    height: number;
    size_bytes: number;
    mime: string;
    /** Opcionales: si vienen, deben coincidir con el `at` y el actor del evento FOTO_ANADIDA. */
    created_at?: string;
    uploaded_by?: string;
  }[];
  comments: { comment_id: string; element_id: string | null; user_id: string; text: string; created_at: string }[];
  signatures: {
    role: string;
    user_id: string;
    signed_at: string;
    name_commit?: string | null;
    full_name: string | null;
    nonce: string | null;
    anonymized: boolean;
  }[];
}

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
  /** Datos que el HMAC cubre además de la raíz. */
  sealed: SealedData;
  records: Records;
  qrRoot?: string | null;
}

/** Fotos añadidas y no retiradas según la cadena. */
export function livePhotos(chain: readonly StoredEvent[]): [string, string][] {
  const added = new Map<string, string>();
  for (const ev of chain) {
    // Un evento corrupto no debe romper la verificación: lo detectan la cadena y checkRecords.
    const data: unknown = ev.data;
    if (typeof data !== 'object' || data === null || Array.isArray(data)) continue;
    const { photo_id, sha256_stored } = data as Record<string, unknown>;
    if (typeof photo_id !== 'string') continue;
    if (ev.type === 'FOTO_ANADIDA') added.set(photo_id, String(sha256_stored));
    else if (ev.type === 'FOTO_RETIRADA') added.delete(photo_id);
  }
  return [...added];
}

async function checkClosing(input: VerifyInput): Promise<VerifyProblem[]> {
  const { inspectionId, chain, rooms, photos } = input;
  const closing = chain[chain.length - 1];
  if (chain.filter((e) => e.type === 'CERRADA').length > 1) {
    return [{ code: 'CHAIN_BROKEN', detail: 'hay más de un evento CERRADA' }];
  }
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

/** Igualdad estricta de valores; lo que no es canónico nunca coincide. */
function same(expected: unknown, actual: unknown): boolean {
  try {
    return canonicalize(expected) === canonicalize(actual);
  } catch (error) {
    if (!(error instanceof CanonicalError)) throw error;
    return false;
  }
}

async function signatureMatches(row: Records['signatures'][number], event: StoredEvent): Promise<boolean> {
  const commit = event.data.name_commit;
  if (row.user_id !== event.actor || row.signed_at !== event.at) return false;
  if (row.name_commit != null && row.name_commit !== commit) return false;
  // Solo la baja de cuenta borra el nombre.
  if (row.full_name === null || row.nonce === null) return row.anonymized;
  try {
    return (await nameCommit(row.nonce, row.full_name)) === commit;
  } catch (error) {
    if (!(error instanceof CanonicalError)) throw error;
    return false;
  }
}

/** Contrasta con la cadena lo que se muestra desde las tablas. */
async function checkRecords(chain: readonly StoredEvent[], records: Records): Promise<VerifyProblem[]> {
  const problems: VerifyProblem[] = [];
  const mismatch = (detail: string, photo_id?: string) => {
    problems.push({ code: 'STATE_DIGEST', detail, ...(photo_id ? { photo_id } : {}) });
  };
  const events = chain.filter((e) => typeof e.data === 'object' && e.data !== null);
  const of = (type: string) => events.filter((e) => e.type === type);
  const data = (e: StoredEvent) => e.data as Record<string, unknown>;

  const created = of('INSPECCION_CREADA')[0];
  for (const field of ['property_id', 'kind'] as const) {
    if (created && field in data(created) && data(created)[field] !== records[field]) {
      mismatch(`la inspección no coincide con la cadena: ${field}`);
    }
  }

  // Identificadores que no son cadena: el evento está corrupto aunque su hash cuadre.
  const malformed = (type: string, key: string) => of(type).some((e) => typeof data(e)[key] !== 'string');
  if (malformed('FOTO_ANADIDA', 'photo_id') || malformed('FOTO_RETIRADA', 'photo_id')) {
    mismatch('evento de foto mal formado');
  }
  if (malformed('COMENTARIO_ANADIDO', 'comment_id')) mismatch('evento de comentario mal formado');

  const added = new Map(of('FOTO_ANADIDA').map((e) => [data(e).photo_id, e]));
  const live = new Set(livePhotos(chain).map(([id]) => id));
  for (const row of records.photos) {
    const event = added.get(row.photo_id);
    const sealed = event ? data(event) : {};
    const differs =
      PHOTO_FIELDS.some((f) => f in sealed && !same(sealed[f], row[f])) ||
      (event !== undefined &&
        ((row.created_at !== undefined && row.created_at !== event.at) ||
          (row.uploaded_by !== undefined && row.uploaded_by !== event.actor)));
    if (differs) mismatch('los datos de la foto no coinciden con la cadena', row.photo_id);
    else if (!live.has(row.photo_id)) mismatch('la foto no está en la cadena', row.photo_id);
  }

  const comments = new Map(
    of('COMENTARIO_ANADIDO').map((e) => [
      data(e).comment_id,
      {
        comment_id: data(e).comment_id,
        element_id: data(e).element_id,
        user_id: e.actor,
        text: data(e).text,
        created_at: e.at,
      },
    ]),
  );
  const rows = new Map(records.comments.map((c) => [c.comment_id as unknown, c]));
  if (comments.size !== rows.size || ![...rows].every(([id, row]) => comments.has(id) && same(comments.get(id), row))) {
    mismatch('los comentarios no coinciden con la cadena');
  }

  const signed = new Map<string, StoredEvent>();
  for (const event of events) {
    if (event.type === 'FIRMAS_REINICIADAS') signed.clear();
    else if (event.type === 'FIRMADA') signed.set(String(data(event).role), event);
  }
  const roles = records.signatures.map((s) => s.role).sort();
  let matches = roles.join() === [...signed.keys()].sort().join();
  for (const row of matches ? records.signatures : []) {
    matches &&= await signatureMatches(row, signed.get(row.role)!);
  }
  if (!matches) mismatch('las firmas no coinciden con la cadena');
  return problems;
}

/** Pasos 1-4 de la verificación. Lista vacía = íntegra. */
export async function verifyInspection(input: VerifyInput): Promise<VerifyProblem[]> {
  const { inspectionId, chain, photos, sealRoot, sealMac: mac, sealKey, qrRoot = null } = input;
  const problems = [
    ...(await verifyChain(inspectionId, chain)),
    ...(await checkClosing(input)),
    ...checkPhotos(photos, input.diskSha),
    ...(await checkRecords(chain, input.records)),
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
    if ((await sealMac(sealKey, sealRoot, input.sealed)) !== mac) {
      problems.push({ code: 'MAC_INVALID', detail: 'el HMAC del sello no es válido: raíz, PDF, fecha o datos de la vivienda' });
    }
  } catch (error) {
    if (!(error instanceof CanonicalError)) throw error;
    problems.push({ code: 'MAC_INVALID', detail: `datos del sello no válidos: ${error.message}` });
  }
  if (qrRoot !== null && qrRoot !== (root ?? sealRoot)) {
    problems.push({ code: 'QR_ROOT_MISMATCH', detail: 'la raíz del QR no coincide' });
  }
  return problems;
}
