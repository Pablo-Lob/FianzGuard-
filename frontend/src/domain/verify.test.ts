import { describe, expect, it } from 'vitest';
import { CanonicalError, canonicalize } from './canonical.ts';
import { eventBody, eventHash, type StoredEvent } from './chain.ts';
import { nameCommit, rootHash, sealMac, type StateRoom } from './seal.ts';
import { vectors } from './testdata.ts';
import { livePhotos, verifyInspection, type PhotoPair } from './verify.ts';

const { base, cases } = vectors.verify;

describe('verifyInspection: mismos códigos que el back', () => {
  it.each(cases)('$name', async (c) => {
    const v = { ...base, ...c.override };
    const problems = await verifyInspection({
      inspectionId: v.inspection_id,
      chain: v.chain as unknown as StoredEvent[],
      rooms: v.rooms as StateRoom[],
      photos: v.photos as unknown as PhotoPair[],
      diskSha: v.disk_sha as Record<string, string | null>,
      sealRoot: v.seal_root,
      sealMac: v.seal_mac,
      sealKey: v.seal_key,
      qrRoot: v.qr_root,
      sealed: v.sealed,
      records: v.records,
    });
    expect(problems.map((p) => [p.code, p.seq ?? null])).toEqual(c.expected);
  });

  it('livePhotos descarta las retiradas', () => {
    const events = [
      { type: 'FOTO_ANADIDA', data: { photo_id: 'a', sha256_stored: 'x' } },
      { type: 'FOTO_ANADIDA', data: { photo_id: 'b', sha256_stored: 'y' } },
      { type: 'FOTO_RETIRADA', data: { photo_id: 'a' } },
    ] as unknown as StoredEvent[];
    expect(livePhotos(events)).toEqual([['b', 'y']]);
  });
});

/** Verifica la entrada base con los cambios indicados. */
function verifyWith(override: Record<string, unknown>) {
  const v = { ...base, ...override };
  return verifyInspection({
    inspectionId: v.inspection_id,
    chain: v.chain as unknown as StoredEvent[],
    rooms: v.rooms as StateRoom[],
    photos: v.photos as unknown as PhotoPair[],
    diskSha: v.disk_sha as Record<string, string | null>,
    sealRoot: v.seal_root,
    sealMac: v.seal_mac,
    sealKey: v.seal_key,
    qrRoot: v.qr_root,
    sealed: v.sealed,
    records: v.records,
  });
}
const baseChain = base.chain as unknown as StoredEvent[];
const baseRecords = base.records;
const photoRow = baseRecords.photos[0]!;
const addedEvent = baseChain.find((e) => e.type === 'FOTO_ANADIDA')!;
const withPhotos = (photos: unknown[]) => ({ records: { ...baseRecords, photos } });
const corrupt = (index: number, data: unknown) =>
  baseChain.map((e, i) => (i === index ? ({ ...e, data } as unknown as StoredEvent) : e));

describe('R1: un único CERRADA y el último', () => {
  it('rechaza más de un evento CERRADA', async () => {
    const closing = baseChain[baseChain.length - 1]!;
    const problems = await verifyWith({ chain: [...baseChain, closing] });
    expect(problems).toContainEqual({ code: 'CHAIN_BROKEN', detail: 'hay más de un evento CERRADA' });
  });
});

describe('R3: fecha y autor de la foto', () => {
  it('acepta created_at y uploaded_by que coinciden con el evento', async () => {
    const row = { ...photoRow, created_at: addedEvent.at, uploaded_by: addedEvent.actor };
    expect(await verifyWith(withPhotos([row]))).toEqual([]);
  });

  it('detecta un created_at distinto', async () => {
    const row = { ...photoRow, created_at: '2020-01-01T00:00:00.000Z' };
    expect(await verifyWith(withPhotos([row]))).toEqual([
      { code: 'STATE_DIGEST', detail: 'los datos de la foto no coinciden con la cadena', photo_id: photoRow.photo_id },
    ]);
  });

  it('detecta un uploaded_by distinto', async () => {
    const row = { ...photoRow, uploaded_by: 'otro-usuario' };
    expect(await verifyWith(withPhotos([row]))).toEqual([
      { code: 'STATE_DIGEST', detail: 'los datos de la foto no coinciden con la cadena', photo_id: photoRow.photo_id },
    ]);
  });
});

describe('R4: foto de las tablas ausente de la cadena', () => {
  it('detecta una foto inventada una sola vez', async () => {
    const extra = { ...photoRow, photo_id: 'foto-inventada' };
    expect(await verifyWith(withPhotos([photoRow, extra]))).toEqual([
      { code: 'STATE_DIGEST', detail: 'la foto no está en la cadena', photo_id: 'foto-inventada' },
    ]);
  });
});

describe('R5: eventos corruptos no lanzan excepciones', () => {
  const photoIndex = baseChain.findIndex((e) => e.type === 'FOTO_ANADIDA');
  const commentIndex = baseChain.findIndex((e) => e.type === 'COMENTARIO_ANADIDO');
  const data = (index: number) => baseChain[index]!.data;
  it.each<[string, number, unknown]>([
    ['photo_id numérico', photoIndex, { ...data(photoIndex), photo_id: 5 }],
    ['FOTO_ANADIDA sin photo_id', photoIndex, { sha256_stored: 'x' }],
    ['comment_id numérico', commentIndex, { ...data(commentIndex), comment_id: { a: 1 } }],
    ['data nulo', photoIndex, null],
    ['data que es una lista', commentIndex, []],
  ])('%s', async (_name, index, bad) => {
    const problems = await verifyWith({ chain: corrupt(index, bad) });
    expect(problems.length).toBeGreaterThan(0);
  });

  it('livePhotos ignora eventos sin photo_id o con data inválido', () => {
    const events = [
      { type: 'FOTO_ANADIDA', data: null },
      { type: 'FOTO_ANADIDA', data: { sha256_stored: 'x' } },
      { type: 'FOTO_RETIRADA', data: { photo_id: 7 } },
      { type: 'FOTO_ANADIDA', data: { photo_id: 'a', sha256_stored: 'x' } },
    ] as unknown as StoredEvent[];
    expect(livePhotos(events)).toEqual([['a', 'x']]);
  });
});

describe('rechazos compartidos', () => {
  it.each(vectors.invalid_timestamp)('marca de tiempo %j', (at) => {
    expect(() => eventBody('i', 1, 'CERRADA', 'a', at, {})).toThrow(CanonicalError);
  });

  it.each(vectors.invalid_prev_hash)('prev_hash %j', (prev) => {
    expect(() => eventHash(prev, eventBody('i', 1, 'CERRADA', 'a', '2026-12-20T09:00:00.000Z', {}))).toThrow(
      CanonicalError,
    );
  });

  it.each(vectors.invalid_nonce)('nonce %j', async (nonce) => {
    await expect(nameCommit(nonce, 'x')).rejects.toThrow(CanonicalError);
  });

  it('rootHash, rootMac y las listas con huecos', async () => {
    const sha = 'a'.repeat(64);
    await expect(rootHash('i', 1, 'x', [])).rejects.toThrow(CanonicalError);
    await expect(rootHash('i', 1, sha, [['p', 'x']])).rejects.toThrow(CanonicalError);
    const { sealed } = vectors.seal_mac;
    await expect(sealMac('k', 'abc', sealed)).rejects.toThrow(CanonicalError);
    await expect(sealMac('', sha, sealed)).rejects.toThrow(/vacía/);
    expect(() => canonicalize({ a: [, 1] })).toThrow(CanonicalError);
  });
});
