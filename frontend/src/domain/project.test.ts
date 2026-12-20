import { describe, expect, it } from 'vitest';
import type { StoredEvent } from './chain.ts';
import { project, type InspectionCreatedData } from './project.ts';
import { demo } from './testdata.ts';

describe('project()', () => {
  it.each(demo.inspections)('reproduce expected_state de $kind', (ins) => {
    const events = ins.events as StoredEvent[];
    const created = events[0];
    if (!created) throw new Error('cadena demo vacía');
    expect(created.type).toBe('INSPECCION_CREADA');
    expect(project(created.data as unknown as InspectionCreatedData, events.slice(1))).toEqual(ins.expected_state);
  });

  const created: InspectionCreatedData = {
    property_id: 'p',
    kind: 'ENTRADA',
    based_on: null,
    template_key: 'estudio',
    rooms: [
      {
        room_id: 'r1',
        template_key: 'bano',
        name: 'Baño',
        position: 1,
        elements: [{ element_id: 'e1', name: 'Grifos', position: 1 }],
      },
    ],
  };

  it('FOTO_RETIRADA quita la foto y deja las demás', () => {
    const state = project(created, [
      { type: 'FOTO_ANADIDA', data: { photo_id: 'f1', element_id: 'e1' } },
      { type: 'FOTO_ANADIDA', data: { photo_id: 'f2', element_id: 'e1' } },
      { type: 'FOTO_RETIRADA', data: { photo_id: 'f1' } },
      { type: 'COMENTARIO_ANADIDO', data: { comment_id: 'c', element_id: 'e1', text: 'x' } },
    ]);
    expect(state[0]?.elements[0]?.photo_ids).toEqual(['f2']);
    expect(state[0]?.elements[0]?.status).toBeNull();
  });

  it('falla ante un elemento que no existe', () => {
    expect(() =>
      project(created, [{ type: 'ELEMENTO_ACTUALIZADO', data: { element_id: 'nope', status: 'BUENO', note: '' } }]),
    ).toThrow(/desconocido/);
  });
});
