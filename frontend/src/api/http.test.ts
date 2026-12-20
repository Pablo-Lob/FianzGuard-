import { afterEach, describe, expect, it, vi } from 'vitest';
import { HttpApi } from './http.ts';

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } });

afterEach(() => sessionStorage.clear());

describe('HttpApi', () => {
  it('guarda el token y lo envía en las siguientes peticiones', async () => {
    const fetcher = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(json({ access_token: 'abc', user: {} }))
      .mockResolvedValueOnce(json([]));
    const api = new HttpApi('/api', fetcher);
    await api.login({ email: 'a@b.test', password: 'x' });
    await api.listProperties();
    expect(fetcher.mock.calls[1]?.[0]).toBe('/api/properties');
    expect(fetcher.mock.calls[1]?.[1]?.headers).toEqual({ Authorization: 'Bearer abc' });
  });

  it('traduce el formato de error del contrato a ApiError', async () => {
    const api = new HttpApi('/api', async () => json({ code: 'INSPECTION_SEALED', message: 'Cerrada' }, 409));
    await expect(api.close('1')).rejects.toMatchObject({ status: 409, code: 'INSPECTION_SEALED', message: 'Cerrada' });
  });

  it('avisa si no hay servidor o responde algo que no es JSON', async () => {
    const down = new HttpApi('/api', () => Promise.reject(new TypeError('fail')));
    vi.spyOn(console, 'error').mockImplementationOnce(() => undefined);
    await expect(down.me()).rejects.toMatchObject({ code: 'NETWORK' });
    const html = new HttpApi('/api', async () => new Response('<html>', { status: 200 }));
    await expect(html.me()).rejects.toMatchObject({ code: 'HTTP_ERROR' });
  });
});
