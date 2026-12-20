import type { Api } from './Api.ts';
import { HttpApi } from './http.ts';

export async function createApi(): Promise<Api> {
  if (import.meta.env.VITE_API_MODE === 'demo') {
    if (!globalThis.crypto?.subtle) throw new Error('El modo demo necesita localhost o HTTPS (WebCrypto).');
    const { DemoApi } = await import('./demo/DemoApi.ts');
    return new DemoApi();
  }
  return new HttpApi(import.meta.env.VITE_API_BASE_URL || '/api');
}
