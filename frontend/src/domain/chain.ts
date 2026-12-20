import { CanonicalError, FORMAT_VERSION, canonicalBytes, canonicalize, utf8 } from './canonical.ts';
import { HEX64_RE, concatBytes, sha256Hex } from './hash.ts';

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

/** Evento tal y como se guarda o se recibe (sin `v`, `inspection_id` ni `canonical`). */
export interface StoredEvent extends EventInput {
  seq: number;
  prev_hash: string;
  hash: string;
}

const GENESIS_PREFIX = 'fianzaguard:genesis:v1:';
const EVENT_PREFIX = utf8('fianzaguard:event:v1\n');
const NEWLINE = utf8('\n');
const TIMESTAMP_RE = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/;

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
  if (!TIMESTAMP_RE.test(at)) throw new CanonicalError('timestamp con formato incorrecto');
  return { v: FORMAT_VERSION, inspection_id: inspectionId, seq, type, actor, at, data };
}

export function eventHash(prevHash: string, body: EventBody): Promise<string> {
  if (!HEX64_RE.test(prevHash)) throw new CanonicalError('prev_hash inválido');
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

export async function verifyChain(inspectionId: string, chain: StoredEvent[]): Promise<boolean> {
  let prev = await genesisHash(inspectionId);
  let lastAt = '';
  for (const [i, ev] of chain.entries()) {
    if (ev.seq !== i + 1 || ev.prev_hash !== prev || ev.at < lastAt) return false;
    const body = eventBody(inspectionId, ev.seq, ev.type, ev.actor, ev.at, ev.data);
    if ((await eventHash(prev, body)) !== ev.hash) return false;
    prev = ev.hash;
    lastAt = ev.at;
  }
  return true;
}
