import { describe, expect, it } from 'vitest';
import { buildChain, genesisHash, verifyChain, type StoredEvent } from './chain.ts';
import { demo, vectors } from './testdata.ts';

describe('cadena: vectores compartidos', () => {
  it.each(vectors.genesis)('genesis de $inspection_id', async (v) => {
    expect(await genesisHash(v.inspection_id)).toBe(v.hash);
  });

  it('buildChain reproduce canonical, prev_hash y hash de cada evento', async () => {
    const chain = await buildChain(vectors.chain.inspection_id, vectors.chain.input);
    expect(chain.map(({ seq, canonical, prev_hash, hash }) => ({ seq, canonical, prev_hash, hash }))).toEqual(
      vectors.chain.expected,
    );
    expect(await verifyChain(vectors.chain.inspection_id, chain)).toEqual([]);
  });
});

describe('cadenas demo', () => {
  it.each(demo.inspections)('la cadena de $kind verifica', async (ins) => {
    expect(await verifyChain(ins.id, ins.events as StoredEvent[])).toEqual([]);
  });

  const entry = demo.inspections[0];
  if (!entry) throw new Error('demo-data.json sin inspecciones');
  const events = entry.events as StoredEvent[];

  it('detecta un byte cambiado en los datos de un evento', async () => {
    const tampered = structuredClone(events);
    const target = tampered[1];
    if (!target) throw new Error('cadena demo demasiado corta');
    target.data = { ...target.data, note: 'cambiado' };
    expect(await verifyChain(entry.id, tampered)).not.toEqual([]);
  });

  it('detecta un hueco en seq', async () => {
    expect(await verifyChain(entry.id, [...events.slice(0, 2), ...events.slice(3)])).not.toEqual([]);
  });

  it('detecta marcas de tiempo decrecientes aunque el hash se recalcule', async () => {
    const inputs = events.map(({ type, actor, at, data }) => ({ type, actor, at, data }));
    const last = inputs[inputs.length - 1];
    if (!last) throw new Error('cadena demo vacía');
    last.at = '2000-01-01T00:00:00.000Z';
    expect(await verifyChain(entry.id, await buildChain(entry.id, inputs))).not.toEqual([]);
  });
});
