import type { StoredEvent } from './chain.ts';
import type { StateRoom } from './seal.ts';

export interface CreatedElement {
  element_id: string;
  name: string;
  position: number;
}

export interface CreatedRoom {
  room_id: string;
  template_key: string;
  name: string;
  position: number;
  elements: CreatedElement[];
}

export interface InspectionCreatedData {
  property_id: string;
  kind: 'ENTRADA' | 'SALIDA';
  based_on: string | null;
  template_key: string;
  rooms: CreatedRoom[];
}

type ProjectableEvent = Pick<StoredEvent, 'type' | 'data'>;

function stringField(data: Record<string, unknown>, key: string): string {
  const value = data[key];
  if (typeof value !== 'string') throw new Error(`El evento no trae el campo de texto ${key}`);
  return value;
}

/** Reduce los eventos posteriores a INSPECCION_CREADA al estado final (igual que project() de gen_shared.py). */
export function project(created: InspectionCreatedData, events: readonly ProjectableEvent[]): StateRoom[] {
  const rooms: StateRoom[] = created.rooms.map((r) => ({
    room_id: r.room_id,
    name: r.name,
    position: r.position,
    elements: r.elements.map((e) => ({
      element_id: e.element_id,
      name: e.name,
      position: e.position,
      status: null,
      note: '',
      photo_ids: [],
    })),
  }));
  const byElement = new Map(rooms.flatMap((r) => r.elements.map((e) => [e.element_id, e] as const)));
  const element = (id: string) => {
    const found = byElement.get(id);
    if (!found) throw new Error(`Elemento desconocido en la cadena: ${id}`);
    return found;
  };

  for (const ev of events) {
    const d = ev.data;
    if (ev.type === 'ELEMENTO_ACTUALIZADO') {
      const e = element(stringField(d, 'element_id'));
      e.status = stringField(d, 'status');
      e.note = stringField(d, 'note');
    } else if (ev.type === 'FOTO_ANADIDA') {
      element(stringField(d, 'element_id')).photo_ids.push(stringField(d, 'photo_id'));
    } else if (ev.type === 'FOTO_RETIRADA') {
      const photoId = stringField(d, 'photo_id');
      for (const e of byElement.values()) {
        const idx = e.photo_ids.indexOf(photoId);
        if (idx !== -1) e.photo_ids.splice(idx, 1);
      }
    }
  }
  return rooms;
}
