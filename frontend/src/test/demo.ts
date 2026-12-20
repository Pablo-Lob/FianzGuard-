// Fábrica de DemoApi para tests: IndexedDB en memoria y sin canvas.
import { IDBFactory } from 'fake-indexeddb';
import { DemoApi } from '../api/demo/DemoApi.ts';

export function createTestApi(): DemoApi {
  const memory = new Map<string, string>();
  return new DemoApi({
    factory: new IDBFactory(),
    sanitize: async (bytes, mime) => ({ bytes, mime, width: 10, height: 10 }),
    toUrl: (_bytes, mime) => `data:${mime};base64,`,
    storage: {
      getItem: (key) => memory.get(key) ?? null,
      setItem: (key, value) => void memory.set(key, value),
      removeItem: (key) => void memory.delete(key),
    },
  });
}

export const TENANT = { email: 'lucia@demo.fianzaguard.test', password: 'Demo-Fianza-2026' };
export const LANDLORD = { email: 'andres@demo.fianzaguard.test', password: 'Demo-Fianza-2026' };

export const jpeg = (marker: number) =>
  new File([new Uint8Array([0xff, 0xd8, 0xff, 0xe0, marker])], 'foto.jpg', { type: 'image/jpeg' });
