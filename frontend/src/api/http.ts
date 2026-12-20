import { ApiError, type Api } from './Api.ts';
import type * as T from './types.ts';

const TOKEN_KEY = 'fg-token';
const enc = encodeURIComponent;

export class HttpApi implements Api {
  readonly mode = 'http' as const;
  private readonly base: string;
  private readonly fetcher: typeof fetch;

  constructor(base = '/api', fetcher: typeof fetch = (...args) => fetch(...args)) {
    this.base = base.replace(/\/$/, '');
    this.fetcher = fetcher;
  }

  private async request<R>(method: string, path: string, body?: unknown): Promise<R> {
    const headers: Record<string, string> = {};
    const token = sessionStorage.getItem(TOKEN_KEY);
    if (token) headers.Authorization = `Bearer ${token}`;
    let payload: BodyInit | undefined;
    if (body instanceof FormData) payload = body;
    else if (body !== undefined) {
      headers['Content-Type'] = 'application/json';
      payload = JSON.stringify(body);
    }
    let res: Response;
    try {
      res = await this.fetcher(this.base + path, { method, headers, body: payload });
    } catch (error) {
      console.error(error);
      throw new ApiError(0, 'NETWORK', 'No se puede conectar con el servidor.');
    }
    if (res.status === 204) return undefined as R;
    const isJson = res.headers.get('content-type')?.includes('json') ?? false;
    const data: unknown = isJson ? await res.json() : null;
    if (!res.ok || !isJson) {
      const err = data as Partial<T.ErrorOut> | null;
      if (res.status === 401) sessionStorage.removeItem(TOKEN_KEY);
      throw new ApiError(
        res.status,
        err?.code ?? 'HTTP_ERROR',
        err?.message ?? `Respuesta no válida del servidor (${res.status}).`,
        err?.fields ?? null,
      );
    }
    return data as R;
  }

  private upload<R>(path: string, file: File): Promise<R> {
    const form = new FormData();
    form.set('file', file);
    return this.request<R>('POST', path, form);
  }

  /** Las URL firmadas llegan relativas al servidor: se resuelven contra el origen de la API. */
  private absolute(url: string): string {
    return url.startsWith('/') ? new URL(url, new URL(this.base, globalThis.location.href)).href : url;
  }
  private photo = (p: T.PhotoOut): T.PhotoOut => ({
    ...p,
    url: this.absolute(p.url),
    thumb_url: this.absolute(p.thumb_url),
  });
  private element = (e: T.ElementOut): T.ElementOut => ({ ...e, photos: e.photos.map(this.photo) });
  private inspection = (i: T.InspectionDetail): T.InspectionDetail => ({
    ...i,
    report_url: this.absolute(i.report_url),
    rooms: i.rooms.map((r) => ({ ...r, elements: r.elements.map(this.element) })),
  });

  private async session(path: string, body: unknown): Promise<T.AuthOut> {
    const auth = await this.request<T.AuthOut>('POST', path, body);
    sessionStorage.setItem(TOKEN_KEY, auth.access_token);
    return auth;
  }

  register(i: T.RegisterIn) {
    return this.session('/auth/register', i);
  }
  login(i: T.LoginIn) {
    return this.session('/auth/login', i);
  }
  logout() {
    sessionStorage.removeItem(TOKEN_KEY);
  }
  me() {
    return this.request<T.UserOut>('GET', '/me');
  }
  async deleteAccount(password: string) {
    await this.request<void>('DELETE', '/me', { password });
    this.logout();
  }
  templates() {
    return this.request<T.TemplatesOut>('GET', '/templates');
  }
  listProperties() {
    return this.request<T.PropertySummary[]>('GET', '/properties');
  }
  createProperty(i: T.PropertyIn) {
    return this.request<T.PropertyDetail>('POST', '/properties', i);
  }
  getProperty(id: string) {
    return this.request<T.PropertyDetail>('GET', `/properties/${enc(id)}`);
  }
  createInvitation(id: string) {
    return this.request<T.InvitationOut>('POST', `/properties/${enc(id)}/invitations`);
  }
  previewInvitation(token: string) {
    return this.request<T.InvitationPreview>('GET', `/invitations/${enc(token)}`);
  }
  acceptInvitation(token: string) {
    return this.request<T.PropertyDetail>('POST', `/invitations/${enc(token)}/accept`);
  }
  async createInspection(id: string, i: T.InspectionIn) {
    return this.inspection(await this.request('POST', `/properties/${enc(id)}/inspections`, i));
  }
  async getInspection(id: string) {
    return this.inspection(await this.request('GET', `/inspections/${enc(id)}`));
  }
  async updateElement(id: string, elementId: string, p: T.ElementPatch) {
    return this.element(await this.request('PATCH', `/inspections/${enc(id)}/elements/${enc(elementId)}`, p));
  }
  async uploadPhoto(id: string, elementId: string, file: File) {
    return this.photo(await this.upload(`/inspections/${enc(id)}/elements/${enc(elementId)}/photos`, file));
  }
  removePhoto(id: string, photoId: string) {
    return this.request<void>('DELETE', `/inspections/${enc(id)}/photos/${enc(photoId)}`);
  }
  addComment(id: string, c: T.CommentIn) {
    return this.request<T.CommentOut>('POST', `/inspections/${enc(id)}/comments`, c);
  }
  async sign(id: string, s: T.SignIn) {
    return this.inspection(await this.request('POST', `/inspections/${enc(id)}/sign`, s));
  }
  close(id: string) {
    return this.request<T.SealOut>('POST', `/inspections/${enc(id)}/close`);
  }
  events(id: string) {
    return this.request<T.EventOut[]>('GET', `/inspections/${enc(id)}/events`);
  }
  async comparison(id: string): Promise<T.ComparisonOut> {
    const out = await this.request<T.ComparisonOut>('GET', `/inspections/${enc(id)}/comparison`);
    return {
      ...out,
      items: out.items.map((i) => ({
        ...i,
        entry_photos: i.entry_photos.map(this.photo),
        exit_photos: i.exit_photos.map(this.photo),
      })),
    };
  }
  verify(id: string, qrRoot?: string) {
    const query = qrRoot ? `?r=${enc(qrRoot)}` : '';
    return this.request<T.VerifyOut>('GET', `/public/verify/${enc(id)}${query}`);
  }
  verifyPhoto(id: string, file: File) {
    return this.upload<T.PhotoCheckOut>(`/public/verify/${enc(id)}/photo`, file);
  }
  verifyPdf(id: string, file: File) {
    return this.upload<T.PdfCheckOut>(`/public/verify/${enc(id)}/pdf`, file);
  }
}
