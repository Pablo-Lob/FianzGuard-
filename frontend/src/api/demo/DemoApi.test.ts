import { beforeEach, describe, expect, it } from 'vitest';
import seed from '../../../../shared/demo-data.json';
import { createTestApi, jpeg, LANDLORD, TENANT } from '../../test/demo.ts';
import type { DemoApi } from './DemoApi.ts';
import type { DState } from './model.ts';
import type { DemoStore } from './store.ts';

const entry = seed.inspections[0]!;
const exit = seed.inspections[1]!;

let api: DemoApi;
beforeEach(() => {
  api = createTestApi();
});

describe('seed', () => {
  it('verifica la entrada del seed con la misma raíz que el back', async () => {
    const out = await api.verify(entry.id, entry.seal!.root_hash);
    expect(out.problems).toEqual([]);
    expect(out.result).toBe('INTEGRO');
    expect(out.root_hash).toBe(entry.seal!.root_hash);
    expect(out.qr_root_matches).toBe(true);
  });

  it('marca la salida en borrador como no sellada', async () => {
    expect((await api.verify(exit.id)).result).toBe('NO_SELLADA');
  });

  it('detecta la manipulación de un byte y se restaura al reiniciar', async () => {
    const photoId = (await api.verify(entry.id)).photos[0]!.id;
    await api.demoTamperPhoto(photoId);
    const tampered = await api.verify(entry.id);
    expect(tampered.result).toBe('MANIPULADO');
    expect(tampered.problems.map((p) => p.code)).toContain('PHOTO_HASH');
    await api.demoReset();
    expect((await api.verify(entry.id)).result).toBe('INTEGRO');
  });

  it('detecta un enlace con otra raíz', async () => {
    const out = await api.verify(entry.id, '0'.repeat(64));
    expect(out.problems.map((p) => p.code)).toEqual(['QR_ROOT_MISMATCH']);
  });

  it('compara entrada y salida sin imputar el desgaste normal', async () => {
    await api.login(TENANT);
    const out = await api.comparison(exit.id);
    expect(out.summary.imputable).toBe(3);
    expect(out.summary.wear).toBe(0); // el desgaste del seed ya constaba en la entrada
    expect(out.items.filter((i) => i.exit_status === 'DESGASTE_NORMAL').every((i) => !i.imputable)).toBe(true);
  });
});

async function newInspection() {
  await api.login(TENANT);
  const property = await api.createProperty({
    address: 'Calle Falsa 1',
    reference: 'Prueba',
    contract_start: '2026-01-01',
    deposit_cents: 90000,
    role: 'INQUILINO',
  });
  const invitation = await api.createInvitation(property.id);
  await api.login(LANDLORD);
  await api.acceptInvitation(invitation.token);
  await api.login(TENANT);
  const inspection = await api.createInspection(property.id, { kind: 'ENTRADA', template_key: 'estudio' });
  return { property, invitation, inspection };
}

const firstElement = (i: { rooms: { elements: { id: string }[] }[] }) => i.rooms[0]!.elements[0]!.id;

const current = async (id: string) => (await api.getInspection(id)).version;

describe('flujo completo', () => {
  it('no deja firmar una versión que ya no es la vigente', async () => {
    const { inspection } = await newInspection();
    await api.updateElement(inspection.id, firstElement(inspection), { status: 'BUENO', note: '', version: 1 });
    await expect(api.sign(inspection.id, { full_name: 'Lucía', accept: true, version: 1 })).rejects.toMatchObject({
      code: 'VERSION_CONFLICT',
    });
  });

  it('la baja conserva el borrador con aportaciones de la otra parte y anula las firmas', async () => {
    const { property, inspection } = await newInspection();
    const element = firstElement(inspection);
    await api.login(LANDLORD);
    await api.uploadPhoto(inspection.id, element, jpeg(1));
    await api.login(TENANT);
    await api.addComment(inspection.id, { element_id: null, text: 'Visto' });
    await api.sign(inspection.id, { full_name: 'Lucía', accept: true, version: await current(inspection.id) });
    await api.deleteAccount(TENANT.password);

    await api.login(LANDLORD);
    const kept = await api.getInspection(inspection.id);
    expect(kept.status).toBe('BORRADOR');
    expect(kept.signatures).toEqual([]);
    expect(kept.rooms[0]!.elements[0]!.photos).toHaveLength(1);
    expect(kept.comments[0]!.author_role).toBe('INQUILINO');
    expect((await api.getProperty(property.id)).members.map((m) => m.role)).toEqual(['CASERO']);
  });

  it('recorre, firma en orden, sella, verifica y ya no admite cambios', async () => {
    const { inspection } = await newInspection();
    const element = firstElement(inspection);
    await api.updateElement(inspection.id, element, { status: 'DANADO', note: 'Golpe', version: inspection.version });
    const photo = await api.uploadPhoto(inspection.id, element, jpeg(1));
    await api.addComment(inspection.id, { element_id: null, text: 'Todo correcto' });

    await api.login(LANDLORD);
    await expect(api.sign(inspection.id, { full_name: 'Andrés', accept: true, version: await current(inspection.id) })).rejects.toMatchObject({
      code: 'INVALID_STATE',
    });
    await api.login(TENANT);
    await api.sign(inspection.id, {
      full_name: 'Lucía Prueba',
      accept: true,
      version: await current(inspection.id),
      drawn_png_base64: 'iVBORw0K',
    });
    await api.login(LANDLORD);
    const signed = await api.sign(inspection.id, {
      full_name: 'Andrés Prueba',
      accept: true,
      version: await current(inspection.id),
    });
    expect(signed.status).toBe('FIRMADA_AMBOS');

    const seal = await api.close(inspection.id);
    expect(seal.photo_count).toBe(1);
    expect((await api.verify(inspection.id, seal.root_hash)).result).toBe('INTEGRO');
    expect((await api.verifyPhoto(inspection.id, jpeg(1))).match).toBe(true);
    expect((await api.verifyPhoto(inspection.id, jpeg(2))).match).toBe(false);
    const pdf = new File([`raiz ${seal.root_hash}`], 'informe.pdf');
    expect(await api.verifyPdf(inspection.id, pdf)).toMatchObject({ match: true, method: 'ROOT' });
    await expect(api.removePhoto(inspection.id, photo.id)).rejects.toMatchObject({ code: 'INSPECTION_SEALED' });
  });

  it('anula las firmas al editar', async () => {
    const { inspection } = await newInspection();
    await api.sign(inspection.id, { full_name: 'Lucía', accept: true, version: await current(inspection.id) });
    const signed = await api.getInspection(inspection.id);
    await api.updateElement(inspection.id, firstElement(inspection), {
      status: 'BUENO',
      note: '',
      version: signed.version,
    });
    const after = await api.getInspection(inspection.id);
    expect(after.status).toBe('BORRADOR');
    expect(after.signatures).toEqual([]);
    expect((await api.events(inspection.id)).map((e) => e.type)).toContain('FIRMAS_REINICIADAS');
  });

  it('sube version con cada escritura de contenido, pero no con los comentarios', async () => {
    const { inspection } = await newInspection();
    const element = firstElement(inspection);
    expect(inspection.version).toBe(1);
    await api.addComment(inspection.id, { element_id: null, text: 'Revisado' });
    expect((await api.getInspection(inspection.id)).version).toBe(1);
    await api.updateElement(inspection.id, element, { status: 'BUENO', note: '', version: 1 });
    await api.uploadPhoto(inspection.id, element, jpeg(1));
    expect((await api.getInspection(inspection.id)).version).toBe(3);
  });

  it('rechaza versiones antiguas, ficheros que no son fotos e invitaciones usadas', async () => {
    const { inspection, invitation } = await newInspection();
    const element = firstElement(inspection);
    await expect(
      api.updateElement(inspection.id, element, { status: 'BUENO', note: '', version: 0 }),
    ).rejects.toMatchObject({ code: 'VERSION_CONFLICT' });
    await expect(api.uploadPhoto(inspection.id, element, new File(['hola'], 'x.jpg'))).rejects.toMatchObject({
      code: 'INVALID_FILE',
    });
    await expect(api.previewInvitation(invitation.token)).rejects.toMatchObject({ code: 'INVITATION_USED' });
  });

  it('aísla las viviendas ajenas y abre la salida solo con la entrada sellada', async () => {
    const { property, inspection } = await newInspection();
    await expect(api.createInspection(property.id, { kind: 'SALIDA' })).rejects.toMatchObject({
      code: 'INVALID_STATE',
    });
    await api.register({ email: 'otra@example.test', password: 'clave-de-prueba-1', display_name: 'Otra' });
    await expect(api.getInspection(inspection.id)).rejects.toMatchObject({ code: 'NOT_FOUND' });
    await expect(api.getProperty(property.id)).rejects.toMatchObject({ code: 'NOT_FOUND' });
  });

  describe('R8: close comprueba antes de sellar', () => {
    /** Inspección con una foto y las dos firmas, lista para cerrar. */
    async function readyToClose() {
      const { inspection } = await newInspection();
      const photo = await api.uploadPhoto(inspection.id, firstElement(inspection), jpeg(1));
      await api.sign(inspection.id, { full_name: 'Lucía', accept: true, version: await current(inspection.id) });
      await api.login(LANDLORD);
      await api.sign(inspection.id, { full_name: 'Andrés', accept: true, version: await current(inspection.id) });
      return { id: inspection.id, photoId: photo.id };
    }
    const store = () => (api as unknown as { store: DemoStore }).store;
    const dirty = (id: string) => api.events(id).then((e) => e.length);

    it('no sella una cadena alterada y no cambia nada', async () => {
      const { id } = await readyToClose();
      const state = (await store().readState<DState>())!;
      state.inspections.find((i) => i.id === id)!.events[1]!.data = { photo_id: 'x' };
      await store().writeState(state);
      const before = await dirty(id);
      await expect(api.close(id)).rejects.toMatchObject({ status: 409, code: 'INVALID_STATE' });
      expect(await dirty(id)).toBe(before);
      expect((await api.getInspection(id)).status).toBe('FIRMADA_AMBOS');
    });

    it('no sella si la cadena ya contiene CERRADA', async () => {
      const { id } = await readyToClose();
      const state = (await store().readState<DState>())!;
      const insp = state.inspections.find((i) => i.id === id)!;
      // Se reconstruye una cadena válida con un CERRADA previo: el estado dice que aún no está cerrada.
      const { buildChain } = await import('../../domain/chain.ts');
      const chain = await buildChain(
        id,
        insp.events.map(({ type, actor, at, data }) => ({ type, actor, at, data })),
      );
      const last = chain.at(-1)!;
      const extra = await buildChain(id, [
        ...chain,
        { type: 'CERRADA', actor: last.actor, at: last.at, data: { state_digest: 'x', photo_count: 0 } },
      ]);
      insp.events = extra.map(({ canonical: _c, ...e }) => e);
      await store().writeState(state);
      await expect(api.close(id)).rejects.toMatchObject({ status: 409, code: 'INVALID_STATE' });
      expect((await api.getInspection(id)).status).toBe('FIRMADA_AMBOS');
    });

    it('no sella si los bytes de una foto vigente no dan su sha256_stored', async () => {
      const { id, photoId } = await readyToClose();
      await api.demoTamperPhoto(photoId);
      const before = await dirty(id);
      await expect(api.close(id)).rejects.toMatchObject({ status: 409, code: 'INVALID_STATE' });
      expect(await dirty(id)).toBe(before);
    });

    it('no sella si falta el fichero de una foto vigente', async () => {
      const { id, photoId } = await readyToClose();
      await store().deleteBlob(photoId);
      await expect(api.close(id)).rejects.toMatchObject({ status: 409, code: 'INVALID_STATE' });
    });
  });

  describe('R9: baja de cuenta', () => {
    it('borra las invitaciones sin usar del usuario y usa el nombre del back', async () => {
      await api.login(TENANT);
      const property = await api.createProperty({
        address: 'Calle Falsa 2',
        reference: 'Baja',
        contract_start: '2026-01-01',
        deposit_cents: 1000,
        role: 'INQUILINO',
      });
      const pending = await api.createInvitation(property.id);
      const store = (api as unknown as { store: DemoStore }).store;
      expect((await store.readState<DState>())!.invitations.some((i) => !i.used)).toBe(true);

      await api.deleteAccount(TENANT.password);

      const state = (await store.readState<DState>())!;
      expect(state.invitations.filter((i) => !i.used)).toEqual([]);
      await expect(api.previewInvitation(pending.token)).rejects.toMatchObject({ code: 'NOT_FOUND' });
    });

    it('anonimiza el nombre como "Usuario eliminado"', async () => {
      const { property } = await newInspection();
      await api.deleteAccount(TENANT.password);
      await api.login(LANDLORD);
      const members = (await api.getProperty(property.id)).members;
      expect(members.map((m) => m.display_name)).not.toContain('Cuenta eliminada');
      const state = (await (api as unknown as { store: DemoStore }).store.readState<DState>())!;
      expect(state.users.find((u) => u.email === '')?.display_name).toBe('Usuario eliminado');
    });
  });
});
