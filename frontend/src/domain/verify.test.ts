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
