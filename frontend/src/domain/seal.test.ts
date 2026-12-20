import { describe, expect, it } from 'vitest';
import type { StoredEvent } from './chain.ts';
import { sha256Hex } from './hash.ts';
import { project, type InspectionCreatedData } from './project.ts';
import { nameCommit, rootHash, sealMac, stateDigest } from './seal.ts';
import { base64ToBytes, demo, demoPhotoBytes, vectors } from './testdata.ts';

describe('sello: vectores compartidos', () => {
  it('state_digest', async () => {
    expect(await stateDigest(vectors.state_digest.inspection_id, vectors.state_digest.rooms)).toBe(
      vectors.state_digest.expected,
    );
  });

  it('root', async () => {
    const r = vectors.root;
    const photos = r.photos.map(([pid, sha]) => [pid ?? '', sha ?? ''] as const);
    expect(await rootHash(r.inspection_id, r.event_count, r.last_event_hash, photos)).toBe(r.expected);
  });

  it('seal_mac', async () => {
    const { key, root, sealed, expected } = vectors.seal_mac;
    expect(await sealMac(key, root, sealed)).toBe(expected);
  });

  it.each(vectors.name_commit)('name_commit de $name', async (v) => {
    expect(await nameCommit(v.nonce, v.name)).toBe(v.expected);
  });

  it.each(vectors.photo_sha256)('sha256 de foto $sha256', async (v) => {
    expect(await sha256Hex(base64ToBytes(v.base64))).toBe(v.sha256);
  });
});

describe('sello de la ENTRADA demo', () => {
  const entry = demo.inspections.find((i) => i.kind === 'ENTRADA');
  if (!entry?.seal) throw new Error('demo-data.json sin ENTRADA sellada');
  const seal = entry.seal;
  const events = entry.events as StoredEvent[];
  const last = events[events.length - 1];
  if (!last) throw new Error('cadena demo vacía');

  it('el último evento es CERRADA y coincide con el sello', () => {
    expect(last.type).toBe('CERRADA');
    expect(events.length).toBe(seal.event_count);
    expect(last.data).toEqual({ state_digest: seal.state_digest, photo_count: seal.photo_count });
  });

  it('la raíz recalculada es seal.root_hash y la de demo_roots', async () => {
    const photos = events
      .filter((e) => e.type === 'FOTO_ANADIDA')
      .map((e) => [String(e.data.photo_id), String(e.data.sha256_stored)] as const);
    const root = await rootHash(entry.id, events.length, last.hash, photos);
    expect(root).toBe(seal.root_hash);
    expect(vectors.demo_roots).toContainEqual({ inspection_id: entry.id, root_hash: root });
    const sealed = { pdf_sha256: '', sealed_at: seal.sealed_at, property: demo.property };
    expect(await sealMac(demo.seal_key_demo, root, sealed)).toBe(seal.root_mac_demo);
  });

  it('el state_digest proyectado coincide con el del evento CERRADA', async () => {
    const created = events[0];
    if (!created) throw new Error('cadena demo vacía');
    const state = project(created.data as unknown as InspectionCreatedData, events.slice(1));
    expect(await stateDigest(entry.id, state)).toBe(seal.state_digest);
  });

  it('los name_commit de las firmas se reproducen con nombre y nonce', async () => {
    const commits = events.filter((e) => e.type === 'FIRMADA').map((e) => e.data.name_commit);
    const expected = await Promise.all(entry.signatures.map((s) => nameCommit(s.nonce, s.full_name)));
    expect(commits).toEqual(expected);
  });
});

describe('fotos demo', () => {
  it.each(demo.photos)('$file tiene el sha256 y el tamaño declarados', async (p) => {
    const bytes = demoPhotoBytes(p.file);
    expect(bytes.length).toBe(p.size_bytes);
    expect(await sha256Hex(bytes)).toBe(p.sha256);
  });
});
