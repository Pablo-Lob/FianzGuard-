import { CanonicalError, FORMAT_VERSION, canonicalBytes, canonicalize, utf8 } from './canonical.ts';
import { concatBytes, isHex64, sha256Hex } from './hash.ts';
import type { VerifyProblem } from '../api/types.ts';

export type EventType =
  | 'INSPECCION_CREADA'
  | 'ELEMENTO_ACTUALIZADO'
  | 'FOTO_ANADIDA'
  | 'FOTO_RETIRADA'
  | 'COMENTARIO_ANADIDO'
  | 'FIRMADA'
  | 'FIRMAS_REINICIADAS'
  | 'CERRADA';

export type EventData = Record<string, unknown>;

export interface EventInput {
  type: string;
  actor: string;
  at: string;
  data: EventData;
}

export interface EventBody extends EventInput {
  v: number;
  inspection_id: string;
  seq: number;
}

export interface ChainedEvent extends EventBody {
  canonical: string;
  prev_hash: string;
  hash: string;
}

/** Evento tal y como se guarda o se recibe; `v`, `inspection_id` y `canonical` solo se comprueban si vienen. */
export interface StoredEvent extends EventInput {
  seq: number;
  prev_hash: string;
  hash: string;
  v?: number;
  inspection_id?: string;
  canonical?: string;
}

const GENESIS_PREFIX = 'fianzaguard:genesis:v1:';
const EVENT_PREFIX = utf8('fianzaguard:event:v1\n');
const NEWLINE = utf8('\n');
const TIMESTAMP_RE = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/;

function isTimestamp(value: unknown): value is string {
  return typeof value === 'string' && TIMESTAMP_RE.test(value);
}

export function genesisHash(inspectionId: string): Promise<string> {
  return sha256Hex(utf8(GENESIS_PREFIX + inspectionId));
}

export function eventBody(
  inspectionId: string,
  seq: number,
  type: string,
  actor: string,
  at: string,
  data: EventData,
): EventBody {
  if (!isTimestamp(at)) throw new CanonicalError('timestamp con formato incorrecto');
  return { v: FORMAT_VERSION, inspection_id: inspectionId, seq, type, actor, at, data };
}

export function eventHash(prevHash: string, body: EventBody): Promise<string> {
  if (!isHex64(prevHash)) throw new CanonicalError('prev_hash inválido');
  return sha256Hex(concatBytes(EVENT_PREFIX, utf8(prevHash), NEWLINE, canonicalBytes(body)));
}

export async function buildChain(inspectionId: string, events: EventInput[]): Promise<ChainedEvent[]> {
  let prev = await genesisHash(inspectionId);
  const out: ChainedEvent[] = [];
  for (const [i, ev] of events.entries()) {
    const body = eventBody(inspectionId, i + 1, ev.type, ev.actor, ev.at, ev.data);
    const hash = await eventHash(prev, body);
    out.push({ ...body, canonical: canonicalize(body), prev_hash: prev, hash });
    prev = hash;
  }
  return out;
}

async function recomputeHash(inspectionId: string, prev: string, ev: StoredEvent): Promise<string> {
  const data: unknown = ev.data;
  if (typeof data !== 'object' || data === null || Array.isArray(data)) {
    throw new CanonicalError('data debe ser un objeto');
  }
  if (ev.v !== undefined && ev.v !== FORMAT_VERSION) throw new CanonicalError('versión de formato distinta de 1');
  if (ev.inspection_id !== undefined && ev.inspection_id !== inspectionId) {
    throw new CanonicalError('el evento pertenece a otra inspección');
  }
  const body = eventBody(inspectionId, ev.seq, ev.type, ev.actor, ev.at, ev.data);
  if (ev.canonical !== undefined && ev.canonical !== canonicalize(body)) {
    throw new CanonicalError('la forma canónica guardada no coincide con el cuerpo');
  }
  return eventHash(prev, body);
}

/**
 * Comprueba seq contiguos, encadenado desde genesis, orden temporal y cada hash (verify_chain del back).
 * Devuelve la lista de problemas, vacía si la cadena es íntegra.
 */
export async function verifyChain(inspectionId: string, chain: readonly StoredEvent[]): Promise<VerifyProblem[]> {
  const problems: VerifyProblem[] = [];
  let prev = await genesisHash(inspectionId);
  let lastAt: string | null = null;
  for (const [i, ev] of chain.entries()) {
    const seq = i + 1;
    if (ev.seq !== seq) {
      problems.push({ code: 'SEQ_GAP', detail: `se esperaba seq ${seq} y hay ${String(ev.seq)}`, seq });
    }
    if (ev.prev_hash !== prev) {
      problems.push({ code: 'CHAIN_BROKEN', detail: 'prev_hash no enlaza con el evento anterior', seq });
    }
    if (isTimestamp(ev.at)) {
      if (lastAt !== null && ev.at < lastAt) {
        problems.push({ code: 'TIME_ORDER', detail: `${ev.at} es anterior a ${lastAt}`, seq });
      }
      lastAt = ev.at;
    }
    let recomputed: string | null = null;
    try {
      recomputed = await recomputeHash(inspectionId, prev, ev);
      if (recomputed !== ev.hash) {
        problems.push({ code: 'EVENT_HASH', detail: 'el hash recalculado no coincide', seq });
      }
    } catch (error) {
      if (!(error instanceof CanonicalError)) throw error;
      problems.push({ code: 'EVENT_HASH', detail: `evento no canónico: ${error.message}`, seq });
    }
    if (isHex64(ev.hash)) prev = ev.hash;
    else if (recomputed !== null) prev = recomputed;
  }
  return problems;
}
