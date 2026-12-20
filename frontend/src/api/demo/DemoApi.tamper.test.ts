// Cambios directos en el almacenamiento de la demo: la verificación tiene que notarlos.
import 'fake-indexeddb/auto';
import { beforeEach, describe, expect, it } from 'vitest';
import seed from '../../../../shared/demo-data.json';
import { createTestApi } from '../../test/demo.ts';
import type { DemoApi } from './DemoApi.ts';
import type { DState } from './model.ts';
import type { DemoStore } from './store.ts';

const entry = seed.inspections[0]!;
const FAKE_SHA = 'a'.repeat(64);

let api: DemoApi;
let store: DemoStore;
beforeEach(async () => {
  api = createTestApi();
  store = (api as unknown as { store: DemoStore }).store;
  await api.verify(entry.id); // carga el seed
});

async function tamper(change: (state: DState) => void) {
  const state = (await store.readState<DState>())!;
  change(state);
  await store.writeState(state);
  return api.verify(entry.id);
}

const inspection = (s: DState) => s.inspections.find((i) => i.id === entry.id)!;

describe('datos fuera del state_digest', () => {
  it.each<[string, (s: DState) => void, string]>([
    ['dirección', (s) => (s.properties[0]!.address = 'Otra calle 2'), 'MAC_INVALID'],
    ['referencia', (s) => (s.properties[0]!.reference = 'Otro piso'), 'MAC_INVALID'],
    ['fecha de contrato', (s) => (s.properties[0]!.contract_start = '2020-01-01'), 'MAC_INVALID'],
    ['fianza', (s) => (s.properties[0]!.deposit_cents = 100), 'MAC_INVALID'],
    ['pdf_sha256', (s) => (inspection(s).seal!.pdf_sha256 = FAKE_SHA), 'MAC_INVALID'],
    ['nombre del firmante', (s) => (inspection(s).signatures[0]!.full_name = 'Otra Persona'), 'STATE_DIGEST'],
    ['fecha de firma', (s) => (inspection(s).signatures[0]!.signed_at = '2020-01-01T00:00:00.000Z'), 'STATE_DIGEST'],
    [
      'comentario insertado',
      (s) =>
        inspection(s).comments.push({
          id: 'inventado',
          element_id: null,
          user_id: seed.users[0]!.id,
          text: 'Todo bien.',
          created_at: '2025-09-01T12:00:00.000Z',
        }),
      'STATE_DIGEST',
    ],
    ['sha256_original', (s) => (inspection(s).photos[0]!.sha256_original = FAKE_SHA), 'STATE_DIGEST'],
    ['fecha de la foto', (s) => (inspection(s).photos[0]!.created_at = '2020-01-01T00:00:00.000Z'), 'STATE_DIGEST'],
  ])('detecta un cambio en %s', async (_name, change, code) => {
    const out = await tamper(change);
    expect(out.result).toBe('MANIPULADO');
    expect(out.problems.map((p) => p.code)).toContain(code);
  });

  it('R4: detecta una foto añadida a las tablas que no está en la cadena', async () => {
    const out = await tamper((s) => {
      const photos = inspection(s).photos;
      photos.push({ ...photos[0]!, id: 'foto-inventada' });
    });
    expect(out.result).toBe('MANIPULADO');
    expect(out.problems).toContainEqual({
      code: 'STATE_DIGEST',
      detail: 'la foto no está en la cadena',
      photo_id: 'foto-inventada',
    });
  });

  it('R2: sello borrado en una inspección con CERRADA es MANIPULADO', async () => {
    const out = await tamper((s) => (inspection(s).seal = null));
    expect(out).toMatchObject({
      result: 'MANIPULADO',
      root_hash: null,
      sealed_at: null,
      qr_root_matches: null,
      photos: [],
      problems: [{ code: 'CHAIN_BROKEN', detail: 'falta el sello' }],
    });
  });

  it('R2: sello borrado con la cadena cerrada pero el estado vuelto a borrador es MANIPULADO', async () => {
    const out = await tamper((s) => {
      inspection(s).seal = null;
      inspection(s).status = 'BORRADOR';
    });
    expect(out.result).toBe('MANIPULADO');
    expect(out.problems.map((p) => p.code)).toEqual(['CHAIN_BROKEN']);
  });

  it('no confirma un PDF sobre un sello alterado', async () => {
    await tamper((s) => (inspection(s).seal!.pdf_sha256 = FAKE_SHA));
    const file = new File([`%PDF ${entry.seal!.root_hash}`], 'informe.pdf', { type: 'application/pdf' });
    expect((await api.verifyPdf(entry.id, file)).match).toBe(false);
  });
});
