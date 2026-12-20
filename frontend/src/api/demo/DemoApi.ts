// Implementación de Api sin back end (ADR-0007): IndexedDB + el dominio de src/domain.
import templatesJson from '../../../../shared/templates.json';
import { CanonicalError, normalizeText, utf8 } from '../../domain/canonical.ts';
import { eventBody, eventHash, genesisHash, verifyChain, type EventData } from '../../domain/chain.ts';
import { buildComparison } from '../../domain/comparison.ts';
import { sha256Hex, toHex } from '../../domain/hash.ts';
import { project, type CreatedRoom, type InspectionCreatedData } from '../../domain/project.ts';
import { nameCommit, rootHash, sealMac, stateDigest, type SealedData } from '../../domain/seal.ts';
import { livePhotos, verifyInspection, type Records } from '../../domain/verify.ts';
import { ApiError, type Api } from '../Api.ts';
import type {
  AuthOut,
  CommentIn,
  CommentOut,
  ComparisonOut,
  ElementOut,
  ElementPatch,
  EventOut,
  InspectionDetail,
  InspectionIn,
  InspectionSummary,
  InvitationOut,
  InvitationPreview,
  LoginIn,
  PdfCheckOut,
  PhotoCheckOut,
  PhotoOut,
  PropertyDetail,
  PropertyIn,
  PropertySummary,
  RegisterIn,
  Role,
  SealOut,
  SignIn,
  TemplatesOut,
  UserOut,
  VerifyOut,
} from '../types.ts';
import { canvasSanitizer, sniffMime, type Sanitizer } from './images.ts';
import type { DInspection, DPhoto, DProperty, DState, DUser } from './model.ts';
import { SEAL_KEY, SEED, SEED_ENTRY_ID, base64ToBytes, seedEvents, seedPhotoBytes } from './seed.ts';
import { DemoStore } from './store.ts';

const SESSION_KEY = 'fg-demo-user';
const MAX_BYTES = 10 * 1024 * 1024;

export interface DemoOptions {
  factory?: IDBFactory;
  dbName?: string;
  sanitize?: Sanitizer;
  toUrl?: (bytes: ArrayBuffer, mime: string) => string;
  storage?: Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>;
}

const notFound = () => new ApiError(404, 'NOT_FOUND', 'No encontrado.');
const invalidState = (message: string) => new ApiError(409, 'INVALID_STATE', message);
const invalid = (field: string, message: string) =>
  new ApiError(422, 'VALIDATION_ERROR', message, [{ field, message }]);

function text(field: string, value: string, max: number, min = 0): string {
  let out: string;
  try {
    out = normalizeText(value.replace(/\r\n?/g, '\n')).trim();
  } catch (error) {
    if (!(error instanceof CanonicalError)) throw error;
    throw invalid(field, 'El texto contiene caracteres no permitidos.');
  }
  if (out.length < min) throw invalid(field, 'Este campo es obligatorio.');
  if (out.length > max) throw invalid(field, `Máximo ${max} caracteres.`);
  return out;
}

const passwordHash = (email: string, password: string) => sha256Hex(utf8(`fg-demo:${email}:${password}`));
const randomHex = (bytes: number) => toHex(crypto.getRandomValues(new Uint8Array(bytes)));
const userOut = (u: DUser): UserOut => ({ id: u.id, email: u.email, display_name: u.display_name });

async function seedState(store: DemoStore): Promise<DState> {
  await store.clear();
  const users: DUser[] = [];
  for (const u of SEED.users) {
    users.push({
      id: u.id,
      email: u.email,
      display_name: u.display_name,
      password_hash: await passwordHash(u.email, u.password),
    });
  }
  const { created_by: _createdBy, ...property } = SEED.property;
  const inspections: DInspection[] = [];
  for (const [index, source] of SEED.inspections.entries()) {
    const events = seedEvents(index);
    const created = events[0]!.data as unknown as InspectionCreatedData;
    const templateKeys = new Map(created.rooms.map((r) => [r.room_id, r.template_key]));
    const photos: DPhoto[] = [];
    const comments: DInspection['comments'] = [];
    for (const ev of events) {
      const d = ev.data as Record<string, string>;
      if (ev.type === 'FOTO_ANADIDA') {
        const meta = SEED.photos.find((p) => p.photo_id === d.photo_id)!;
        await store.writeBlob(meta.photo_id, { bytes: seedPhotoBytes(meta.file), mime: meta.mime });
        photos.push({
          id: meta.photo_id,
          element_id: d.element_id!,
          sha256_original: d.sha256_original!,
          sha256_stored: d.sha256_stored!,
          width: meta.width,
          height: meta.height,
          size_bytes: meta.size_bytes,
          mime: meta.mime,
          created_at: ev.at,
        });
      } else if (ev.type === 'COMENTARIO_ANADIDO') {
        comments.push({
          id: d.comment_id!,
          element_id: d.element_id ?? null,
          user_id: ev.actor,
          text: d.text!,
          created_at: ev.at,
        });
      }
    }
    const seal = source.seal
      ? {
          root_hash: source.seal.root_hash,
          root_mac: source.seal.root_mac_demo,
          event_count: source.seal.event_count,
          photo_count: source.seal.photo_count,
          sealed_at: source.seal.sealed_at,
          pdf_sha256: '',
        }
      : null;
    inspections.push({
      id: source.id,
      property_id: property.id,
      kind: source.kind as DInspection['kind'],
      status: source.status as DInspection['status'],
      based_on: source.based_on,
      created_at: events[0]!.at,
      closed_at: seal?.sealed_at ?? null,
      version: events.length,
      events,
      rooms: project(created, events.slice(1)).map((r) => ({ ...r, template_key: templateKeys.get(r.room_id)! })),
      photos,
      signatures: source.signatures.map((s) => ({ ...s, role: s.role as Role })),
      comments,
      seal,
    });
  }
  const state: DState = { users, properties: [property as DProperty], inspections, invitations: [] };
  await store.writeState(state);
  return state;
}

export class DemoApi implements Api {
  readonly mode = 'demo' as const;
  private readonly store: DemoStore;
  private readonly sanitize: Sanitizer;
  private readonly toUrl: (bytes: ArrayBuffer, mime: string) => string;
  private readonly storage: NonNullable<DemoOptions['storage']>;
  private readonly urls = new Map<string, string>();
  private queue: Promise<unknown> = Promise.resolve();

  constructor(options: DemoOptions = {}) {
    this.store = new DemoStore(options.factory ?? indexedDB, options.dbName ?? 'fianzaguard-demo-v2');
    this.sanitize = options.sanitize ?? canvasSanitizer;
    this.toUrl = options.toUrl ?? ((bytes, mime) => URL.createObjectURL(new Blob([bytes], { type: mime })));
    this.storage = options.storage ?? localStorage;
  }

  /** Las operaciones se serializan para que dos escrituras no se pisen. */
  private exclusive<T>(op: (state: DState) => Promise<T>, write = false): Promise<T> {
    const run = this.queue.then(async () => {
      const state = (await this.store.readState<DState>()) ?? (await seedState(this.store));
      const result = await op(state);
      if (write) await this.store.writeState(state);
      return result;
    });
    // La cola sigue aunque una operación falle; el error llega a quien la llamó a través de `run`.
    this.queue = run.then(
      () => undefined,
      () => undefined,
    );
    return run;
  }

  // ---------- acceso

  private currentUser(state: DState): DUser {
    const id = this.storage.getItem(SESSION_KEY);
    const user = state.users.find((u) => u.id === id);
    if (!user) throw new ApiError(401, 'UNAUTHORIZED', 'Inicia sesión para continuar.');
    return user;
  }

  private startSession(user: DUser): AuthOut {
    this.storage.setItem(SESSION_KEY, user.id);
    return { access_token: `demo.${user.id}`, token_type: 'bearer', expires_in: 3600, user: userOut(user) };
  }

  register(i: RegisterIn): Promise<AuthOut> {
    return this.exclusive(async (state) => {
      const email = i.email.trim().toLowerCase();
      if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) throw invalid('email', 'El correo no es válido.');
      if (i.password.length < 10) throw invalid('password', 'La contraseña necesita al menos 10 caracteres.');
      const display_name = text('display_name', i.display_name, 60, 1);
      if (state.users.some((u) => u.email === email)) {
        throw new ApiError(409, 'EMAIL_TAKEN', 'Ya existe una cuenta con ese correo.');
      }
      const password_hash = await passwordHash(email, i.password);
      const user = { id: crypto.randomUUID(), email, display_name, password_hash };
      state.users.push(user);
      return this.startSession(user);
    }, true);
  }

  login(i: LoginIn): Promise<AuthOut> {
    return this.exclusive(async (state) => {
      const email = i.email.trim().toLowerCase();
      const hash = await passwordHash(email, i.password);
      const user = state.users.find((u) => u.email === email && u.password_hash === hash);
      if (!user) throw new ApiError(401, 'INVALID_CREDENTIALS', 'Correo o contraseña incorrectos.');
      return this.startSession(user);
    });
  }

  logout(): void {
    this.storage.removeItem(SESSION_KEY);
  }

  me(): Promise<UserOut> {
    return this.exclusive(async (state) => userOut(this.currentUser(state)));
  }

  deleteAccount(password: string): Promise<void> {
    return this.exclusive(async (state) => {
      const user = this.currentUser(state);
      if ((await passwordHash(user.email, password)) !== user.password_hash) {
        throw new ApiError(401, 'INVALID_CREDENTIALS', 'Contraseña incorrecta.');
      }
      for (const property of state.properties.filter((p) => p.members.some((m) => m.user_id === user.id))) {
        const own = state.inspections.filter((i) => i.property_id === property.id);
        const dropped = new Set<DInspection>();
        for (const insp of own) {
          if (insp.status === 'CERRADA') {
            for (const s of insp.signatures) {
              if (s.user_id === user.id) Object.assign(s, { full_name: null, nonce: null });
            }
          } else if (insp.events.every((e) => e.actor === user.id)) {
            dropped.add(insp);
          } else if (insp.status !== 'BORRADOR') {
            await this.beforeEdit(insp, user.id);
            insp.version += 1;
          }
        }
        if (!own.some((i) => i.status === 'CERRADA')) {
          property.former = [...(property.former ?? []), ...property.members.filter((m) => m.user_id === user.id)];
          property.members = property.members.filter((m) => m.user_id !== user.id);
          if (property.members.length === 0) {
            for (const insp of own) dropped.add(insp);
            state.properties = state.properties.filter((p) => p !== property);
          }
        }
        for (const insp of dropped) {
          for (const photo of insp.photos) await this.store.deleteBlob(photo.id);
        }
        state.inspections = state.inspections.filter((i) => !dropped.has(i));
      }
      // Como el back: se borran las invitaciones pendientes que creó (y las de viviendas que ya no existen).
      state.invitations = state.invitations.filter(
        (inv) => inv.used || (inv.inviter_id !== user.id && state.properties.some((p) => p.id === inv.property_id)),
      );
      Object.assign(user, { email: '', display_name: 'Usuario eliminado', password_hash: '' });
      this.logout();
    }, true);
  }

  templates(): Promise<TemplatesOut> {
    return Promise.resolve(templatesJson as TemplatesOut);
  }

  // ---------- viviendas e invitaciones

  private property(state: DState, id: string): { property: DProperty; role: Role; user: DUser } {
    const user = this.currentUser(state);
    const property = state.properties.find((p) => p.id === id);
    const role = property?.members.find((m) => m.user_id === user.id)?.role;
    if (!property || !role) throw notFound();
    return { property, role, user };
  }

  private inspection(state: DState, id: string) {
    const insp = state.inspections.find((i) => i.id === id);
    if (!insp) throw notFound();
    return { insp, ...this.property(state, insp.property_id) };
  }

  private summary(insp: DInspection | undefined): InspectionSummary | null {
    if (!insp) return null;
    const { id, kind, status, created_at, closed_at } = insp;
    return { id, kind, status, created_at, closed_at, progress: progress(insp) };
  }

  private propertyDetail(state: DState, property: DProperty, role: Role): PropertyDetail {
    const of = (kind: string) => state.inspections.find((i) => i.property_id === property.id && i.kind === kind);
    return {
      id: property.id,
      reference: property.reference,
      address: property.address,
      contract_start: property.contract_start,
      deposit_cents: property.deposit_cents,
      my_role: role,
      entry: this.summary(of('ENTRADA')),
      exit: this.summary(of('SALIDA')),
      members: property.members.map((m) => ({
        user_id: m.user_id,
        role: m.role,
        display_name: state.users.find((u) => u.id === m.user_id)?.display_name ?? '',
      })),
    };
  }

  listProperties(): Promise<PropertySummary[]> {
    return this.exclusive(async (state) => {
      const user = this.currentUser(state);
      return state.properties.flatMap((p) => {
        const role = p.members.find((m) => m.user_id === user.id)?.role;
        return role ? [this.propertyDetail(state, p, role)] : [];
      });
    });
  }

  createProperty(i: PropertyIn): Promise<PropertyDetail> {
    return this.exclusive(async (state) => {
      const user = this.currentUser(state);
      if (!/^\d{4}-\d{2}-\d{2}$/.test(i.contract_start)) throw invalid('contract_start', 'Indica una fecha.');
      if (!Number.isSafeInteger(i.deposit_cents) || i.deposit_cents < 0) {
        throw invalid('deposit_cents', 'La fianza debe ser un importe positivo.');
      }
      const property: DProperty = {
        id: crypto.randomUUID(),
        address: text('address', i.address, 200, 1),
        reference: text('reference', i.reference, 80, 1),
        contract_start: i.contract_start,
        deposit_cents: i.deposit_cents,
        members: [{ user_id: user.id, role: i.role }],
      };
      state.properties.push(property);
      return this.propertyDetail(state, property, i.role);
    }, true);
  }

  getProperty(id: string): Promise<PropertyDetail> {
    return this.exclusive(async (state) => {
      const { property, role } = this.property(state, id);
      return this.propertyDetail(state, property, role);
    });
  }

  createInvitation(propertyId: string): Promise<InvitationOut> {
    return this.exclusive(async (state) => {
      const { property, role, user } = this.property(state, propertyId);
      const other: Role = role === 'INQUILINO' ? 'CASERO' : 'INQUILINO';
      if (property.members.some((m) => m.role === other)) {
        throw new ApiError(409, 'ROLE_TAKEN', 'La vivienda ya tiene las dos partes.');
      }
      const token = randomHex(32);
      const expires_at = new Date(Date.now() + 7 * 86_400_000).toISOString();
      state.invitations.push({
        token_hash: await sha256Hex(utf8(token)),
        property_id: propertyId,
        role: other,
        inviter_id: user.id,
        expires_at,
        used: false,
      });
      const url = `${globalThis.location.origin}${globalThis.location.pathname}#/invite/${token}`;
      return { token, url, role: other, expires_at };
    }, true);
  }

  private async invitation(state: DState, token: string) {
    const hash = await sha256Hex(utf8(token));
    const inv = state.invitations.find((x) => x.token_hash === hash);
    if (!inv) throw notFound();
    if (inv.used) throw new ApiError(409, 'INVITATION_USED', 'La invitación ya se ha usado.');
    if (inv.expires_at < new Date().toISOString()) {
      throw new ApiError(410, 'INVITATION_EXPIRED', 'La invitación ha caducado.');
    }
    const property = state.properties.find((p) => p.id === inv.property_id);
    if (!property) throw notFound();
    return { inv, property };
  }

  previewInvitation(token: string): Promise<InvitationPreview> {
    return this.exclusive(async (state) => {
      const { inv, property } = await this.invitation(state, token);
      return {
        property_reference: property.reference,
        inviter_name: state.users.find((u) => u.id === inv.inviter_id)?.display_name ?? '',
        role: inv.role,
        expires_at: inv.expires_at,
      };
    });
  }

  acceptInvitation(token: string): Promise<PropertyDetail> {
    return this.exclusive(async (state) => {
      const user = this.currentUser(state);
      const { inv, property } = await this.invitation(state, token);
      if (property.members.some((m) => m.role === inv.role || m.user_id === user.id)) {
        throw new ApiError(409, 'ROLE_TAKEN', 'Ese papel ya está ocupado o ya eres parte de la vivienda.');
      }
      property.members.push({ user_id: user.id, role: inv.role });
      inv.used = true;
      return this.propertyDetail(state, property, inv.role);
    }, true);
  }

  // ---------- inspecciones

  private async append(insp: DInspection, type: string, actor: string, data: EventData): Promise<string> {
    const last = insp.events.at(-1);
    const now = new Date().toISOString();
    const at = last && last.at > now ? last.at : now;
    const prev = last?.hash ?? (await genesisHash(insp.id));
    const body = eventBody(insp.id, insp.events.length + 1, type, actor, at, data);
    insp.events.push({ ...body, prev_hash: prev, hash: await eventHash(prev, body) });
    return at;
  }

  /** Antes de cambiar contenido: anula las firmas que hubiera. */
  private async beforeEdit(insp: DInspection, actor: string): Promise<void> {
    assertOpen(insp);
    if (insp.status !== 'BORRADOR') {
      await this.append(insp, 'FIRMAS_REINICIADAS', actor, { reason: 'EDICION' });
      insp.signatures = [];
      insp.status = 'BORRADOR';
    }
  }

  createInspection(propertyId: string, i: InspectionIn): Promise<InspectionDetail> {
    return this.exclusive(async (state) => {
      const { user } = this.property(state, propertyId);
      const siblings = state.inspections.filter((x) => x.property_id === propertyId);
      if (siblings.some((x) => x.kind === i.kind)) throw invalidState('Ya existe una inspección de ese tipo.');
      let rooms: CreatedRoom[];
      let templateKey: string;
      let basedOn: string | null = null;
      if (i.kind === 'SALIDA') {
        const entry = siblings.find((x) => x.kind === 'ENTRADA');
        if (entry?.status !== 'CERRADA') throw invalidState('Primero hay que cerrar la inspección de entrada.');
        basedOn = entry.id;
        templateKey = String((entry.events[0]!.data as Record<string, unknown>).template_key);
        rooms = entry.rooms.map((r) => ({
          room_id: crypto.randomUUID(),
          template_key: r.template_key,
          name: r.name,
          position: r.position,
          elements: r.elements.map((e) => ({ element_id: crypto.randomUUID(), name: e.name, position: e.position })),
        }));
      } else {
        const found = buildRooms(i.template_key);
        if (!found) throw invalid('template_key', 'Elige una plantilla.');
        rooms = found;
        templateKey = i.template_key!;
      }
      const insp: DInspection = {
        id: crypto.randomUUID(),
        property_id: propertyId,
        kind: i.kind,
        status: 'BORRADOR',
        based_on: basedOn,
        created_at: '',
        closed_at: null,
        version: 1,
        events: [],
        rooms: [],
        photos: [],
        signatures: [],
        comments: [],
        seal: null,
      };
      const created: InspectionCreatedData = {
        property_id: propertyId,
        kind: i.kind,
        based_on: basedOn,
        template_key: templateKey,
        rooms,
      };
      insp.created_at = await this.append(insp, 'INSPECCION_CREADA', user.id, { ...created });
      const keys = new Map(rooms.map((r) => [r.room_id, r.template_key]));
      insp.rooms = project(created, []).map((r) => ({ ...r, template_key: keys.get(r.room_id)! }));
      state.inspections.push(insp);
      return this.detail(state, insp.id);
    }, true);
  }

  private async photoOut(p: DPhoto): Promise<PhotoOut> {
    const key = `${p.id}:${p.sha256_stored}`;
    let url = this.urls.get(key);
    if (!url) {
      const blob = await this.store.readBlob(p.id);
      url = blob ? this.toUrl(blob.bytes, blob.mime) : '';
      if (url) this.urls.set(key, url);
    }
    return { ...p, url, thumb_url: url };
  }

  private async elementOut(insp: DInspection, id: string): Promise<ElementOut> {
    const element = findElement(insp, id);
    return {
      id: element.element_id,
      name: element.name,
      position: element.position,
      status: element.status as ElementOut['status'],
      note: element.note,
      photos: await Promise.all(insp.photos.filter((p) => p.element_id === id).map((p) => this.photoOut(p))),
    };
  }

  private async detail(state: DState, id: string): Promise<InspectionDetail> {
    const { insp, role } = this.inspection(state, id);
    const rooms = [];
    for (const r of insp.rooms) {
      rooms.push({
        id: r.room_id,
        name: r.name,
        position: r.position,
        template_key: r.template_key,
        elements: await Promise.all(r.elements.map((e) => this.elementOut(insp, e.element_id))),
      });
    }
    return {
      id: insp.id,
      property_id: insp.property_id,
      kind: insp.kind,
      status: insp.status,
      based_on: insp.based_on,
      version: insp.version,
      progress: progress(insp),
      rooms,
      signatures: insp.signatures.map((s) => ({
        role: s.role,
        display_name: s.full_name ?? 'Firmante anonimizado',
        signed_at: s.signed_at,
      })),
      comments: insp.comments.map((c) => commentOut(state, insp, c)),
      seal: insp.seal ? { ...insp.seal, verify_url: verifyUrl(insp.id, insp.seal.root_hash) } : null,
      report_url: insp.id === SEED_ENTRY_ID ? 'demo/entrada.pdf' : `#/informe/${insp.id}`,
      my_role: role,
      next_signer: nextSigner(insp),
    };
  }

  getInspection(id: string): Promise<InspectionDetail> {
    return this.exclusive((state) => this.detail(state, id));
  }

  updateElement(inspectionId: string, elementId: string, p: ElementPatch): Promise<ElementOut> {
    return this.exclusive(async (state) => {
      const { insp, user } = this.inspection(state, inspectionId);
      assertOpen(insp);
      if (p.version !== insp.version) {
        throw new ApiError(409, 'VERSION_CONFLICT', 'La inspección ha cambiado. Recarga e inténtalo de nuevo.');
      }
      const element = findElement(insp, elementId);
      const note = text('note', p.note, 1000);
      await this.beforeEdit(insp, user.id);
      await this.append(insp, 'ELEMENTO_ACTUALIZADO', user.id, { element_id: elementId, status: p.status, note });
      element.status = p.status;
      element.note = note;
      insp.version += 1;
      return this.elementOut(insp, elementId);
    }, true);
  }

  uploadPhoto(inspectionId: string, elementId: string, file: File): Promise<PhotoOut> {
    return this.exclusive(async (state) => {
      const { insp, user } = this.inspection(state, inspectionId);
      assertOpen(insp);
      const element = findElement(insp, elementId);
      if (file.size > MAX_BYTES) throw new ApiError(413, 'FILE_TOO_LARGE', 'La foto supera los 10 MB.');
      const original = await file.arrayBuffer();
      const badFile = () => new ApiError(400, 'INVALID_FILE', 'Solo se admiten fotos JPEG, PNG o WebP.');
      const mime = sniffMime(original);
      if (!mime) throw badFile();
      let clean;
      try {
        clean = await this.sanitize(original, mime);
      } catch (error) {
        console.error(error);
        throw badFile();
      }
      const id = crypto.randomUUID();
      const meta = {
        element_id: elementId,
        sha256_original: await sha256Hex(original),
        sha256_stored: await sha256Hex(clean.bytes),
        width: clean.width,
        height: clean.height,
        size_bytes: clean.bytes.byteLength,
        mime: clean.mime,
      };
      await this.store.writeBlob(id, { bytes: clean.bytes, mime: clean.mime });
      await this.beforeEdit(insp, user.id);
      const created_at = await this.append(insp, 'FOTO_ANADIDA', user.id, { photo_id: id, ...meta });
      const photo: DPhoto = { id, ...meta, created_at };
      insp.photos.push(photo);
      element.photo_ids.push(id);
      insp.version += 1;
      return this.photoOut(photo);
    }, true);
  }

  removePhoto(inspectionId: string, photoId: string): Promise<void> {
    return this.exclusive(async (state) => {
      const { insp, user } = this.inspection(state, inspectionId);
      assertOpen(insp);
      const photo = insp.photos.find((p) => p.id === photoId);
      if (!photo) throw notFound();
      await this.beforeEdit(insp, user.id);
      await this.append(insp, 'FOTO_RETIRADA', user.id, { photo_id: photoId });
      insp.photos = insp.photos.filter((p) => p !== photo);
      const element = findElement(insp, photo.element_id);
      element.photo_ids = element.photo_ids.filter((x) => x !== photoId);
      insp.version += 1;
      await this.store.deleteBlob(photoId);
    }, true);
  }

  addComment(inspectionId: string, c: CommentIn): Promise<CommentOut> {
    return this.exclusive(async (state) => {
      const { insp, user } = this.inspection(state, inspectionId);
      assertOpen(insp);
      if (c.element_id !== null) findElement(insp, c.element_id);
      const body = text('text', c.text, 1000, 1);
      const id = crypto.randomUUID();
      const created_at = await this.append(insp, 'COMENTARIO_ANADIDO', user.id, {
        comment_id: id,
        element_id: c.element_id,
        text: body,
      });
      const comment = { id, element_id: c.element_id, user_id: user.id, text: body, created_at };
      insp.comments.push(comment);
      return commentOut(state, insp, comment);
    }, true);
  }

  sign(inspectionId: string, s: SignIn): Promise<InspectionDetail> {
    return this.exclusive(async (state) => {
      const { insp, role, user } = this.inspection(state, inspectionId);
      assertOpen(insp);
      if (s.version !== insp.version) {
        throw new ApiError(409, 'VERSION_CONFLICT', 'La inspección ha cambiado. Recarga e inténtalo de nuevo.');
      }
      if (role !== nextSigner(insp)) throw invalidState('No es tu turno de firma.');
      if (s.accept !== true) throw invalid('accept', 'Tienes que aceptar para firmar.');
      const fullName = text('full_name', s.full_name, 120, 1);
      const nonce = randomHex(16);
      const drawn = s.drawn_png_base64
        ? await sha256Hex(base64ToBytes(s.drawn_png_base64.replace(/^data:[^,]*,/, '')))
        : null;
      const signed_at = await this.append(insp, 'FIRMADA', user.id, {
        role,
        name_commit: await nameCommit(nonce, fullName),
        accepted: true,
        drawn_sha256: drawn,
      });
      insp.signatures.push({ role, user_id: user.id, full_name: fullName, nonce, signed_at });
      insp.version += 1;
      insp.status = role === 'INQUILINO' ? 'FIRMADA_INQUILINO' : 'FIRMADA_AMBOS';
      return this.detail(state, insp.id);
    }, true);
  }

  close(inspectionId: string): Promise<SealOut> {
    return this.exclusive(async (state) => {
      const { insp, user } = this.inspection(state, inspectionId);
      assertOpen(insp);
      if (insp.status !== 'FIRMADA_AMBOS') throw invalidState('Hacen falta las dos firmas para cerrar.');
      await this.assertSealable(insp);
      const sealedAt = await this.append(insp, 'CERRADA', user.id, {
        state_digest: await stateDigest(insp.id, insp.rooms),
        photo_count: insp.photos.length,
      });
      const root = await rootHash(insp.id, insp.events.length, insp.events.at(-1)!.hash, livePhotos(insp.events));
      insp.status = 'CERRADA';
      insp.closed_at = sealedAt;
      insp.version += 1;
      insp.seal = {
        root_hash: root,
        root_mac: '',
        event_count: insp.events.length,
        photo_count: insp.photos.length,
        sealed_at: sealedAt,
        pdf_sha256: '',
      };
      insp.seal.root_mac = await sealMac(SEAL_KEY, root, sealedData(state, insp));
      return { ...insp.seal, verify_url: verifyUrl(insp.id, root) };
    }, true);
  }

  /** Antes de sellar: cadena íntegra, sin CERRADA previa y fotos vigentes con los bytes guardados. */
  private async assertSealable(insp: DInspection): Promise<void> {
    if ((await verifyChain(insp.id, insp.events)).length > 0) {
      throw invalidState('La cadena de auditoría no es íntegra: no se puede sellar.');
    }
    if (insp.events.some((e) => e.type === 'CERRADA')) {
      throw invalidState('La cadena ya contiene un evento CERRADA: no se puede sellar de nuevo.');
    }
    for (const [photoId, expected] of livePhotos(insp.events)) {
      const blob = await this.store.readBlob(photoId);
      if (!blob || (await sha256Hex(blob.bytes)) !== expected) {
        throw invalidState('Los ficheros de las fotos no coinciden con la cadena: no se puede sellar.');
      }
    }
  }

  events(inspectionId: string): Promise<EventOut[]> {
    return this.exclusive(async (state) => {
      const { insp, property } = this.inspection(state, inspectionId);
      return insp.events.map((e) => ({
        seq: e.seq,
        type: e.type,
        actor_role: [...property.members, ...(property.former ?? [])].find((m) => m.user_id === e.actor)?.role ?? null,
        at: e.at,
        data: e.data,
        prev_hash: e.prev_hash,
        hash: e.hash,
      }));
    });
  }

  comparison(exitId: string): Promise<ComparisonOut> {
    return this.exclusive(async (state) => {
      const exit = await this.detail(state, exitId);
      if (exit.kind !== 'SALIDA' || !exit.based_on) throw invalidState('La comparativa necesita una salida.');
      const entry = await this.detail(state, exit.based_on);
      const { property } = this.property(state, exit.property_id);
      return buildComparison(entry, exit, property.deposit_cents);
    });
  }

  // ---------- verificación pública (sin sesión)

  private publicInspection(state: DState, id: string): DInspection {
    const insp = state.inspections.find((i) => i.id === id);
    if (!insp) throw notFound();
    return insp;
  }

  verify(inspectionId: string, qrRoot?: string): Promise<VerifyOut> {
    return this.exclusive(async (state) => {
      const insp = this.publicInspection(state, inspectionId);
      const base = {
        inspection_id: insp.id,
        kind: insp.kind,
        status: insp.status,
        event_count: insp.events.length,
        photo_count: insp.photos.length,
      };
      if (!insp.seal) {
        // Cadena con CERRADA y sin sello: alguien ha borrado el sello (hashing.md §6).
        const sealMissing = insp.status === 'CERRADA' || insp.events.some((e) => e.type === 'CERRADA');
        return {
          ...base,
          result: sealMissing ? ('MANIPULADO' as const) : ('NO_SELLADA' as const),
          root_hash: null,
          sealed_at: null,
          qr_root_matches: null,
          problems: sealMissing ? [{ code: 'CHAIN_BROKEN' as const, detail: 'falta el sello' }] : [],
          photos: [],
        };
      }
      const diskSha: Record<string, string | null> = {};
      for (const p of insp.photos) {
        const blob = await this.store.readBlob(p.id);
        diskSha[p.id] = blob ? await sha256Hex(blob.bytes) : null;
      }
      const problems = await verifyInspection({
        inspectionId: insp.id,
        chain: insp.events,
        rooms: insp.rooms,
        photos: insp.photos.map((p) => [p.id, p.sha256_stored] as const),
        diskSha,
        sealRoot: insp.seal.root_hash,
        sealMac: insp.seal.root_mac,
        sealKey: SEAL_KEY,
        qrRoot: qrRoot ?? null,
        sealed: sealedData(state, insp),
        records: recordsOf(state, insp),
      });
      return {
        ...base,
        result: problems.length ? ('MANIPULADO' as const) : ('INTEGRO' as const),
        root_hash: insp.seal.root_hash,
        sealed_at: insp.seal.sealed_at,
        qr_root_matches: qrRoot ? !problems.some((p) => p.code === 'QR_ROOT_MISMATCH') : null,
        problems,
        photos: insp.photos.map((p) => ({
          id: p.id,
          sha256_stored: p.sha256_stored,
          ok: diskSha[p.id] === p.sha256_stored,
        })),
      };
    });
  }

  verifyPhoto(inspectionId: string, file: File): Promise<PhotoCheckOut> {
    return this.exclusive(async (state) => {
      const insp = this.publicInspection(state, inspectionId);
      const sha = await sha256Hex(await file.arrayBuffer());
      // Solo se confirma si el hash coincide en la tabla y en la cadena sellada.
      const authentic = await authenticSeal(state, insp);
      const by = (field: 'sha256_stored' | 'sha256_original') =>
        authentic
          ? insp.photos.find(
              (p) =>
                p[field] === sha &&
                insp.events.some(
                  (e) => e.type === 'FOTO_ANADIDA' && e.data.photo_id === p.id && e.data[field] === sha,
                ),
            )
          : undefined;
      const stored = by('sha256_stored');
      const found = stored ?? by('sha256_original');
      return { match: !!found, photo_id: found?.id ?? null, matched_on: stored ? 'STORED' : found ? 'ORIGINAL' : null };
    });
  }

  verifyPdf(inspectionId: string, file: File): Promise<PdfCheckOut> {
    return this.exclusive(async (state) => {
      const insp = this.publicInspection(state, inspectionId);
      if (!insp.seal || !(await authenticSeal(state, insp))) return { match: false, method: null, root_in_pdf: null };
      const bytes = await file.arrayBuffer();
      if (insp.id === SEED_ENTRY_ID && (await matchesDemoPdf(bytes))) {
        return { match: true, method: 'BYTES', root_in_pdf: insp.seal.root_hash };
      }
      const match = new TextDecoder('latin1').decode(bytes).includes(insp.seal.root_hash);
      return { match, method: match ? 'ROOT' : null, root_in_pdf: match ? insp.seal.root_hash : null };
    });
  }

  // ---------- presentación

  demoTamperPhoto(photoId: string): Promise<void> {
    return this.exclusive(async () => {
      const blob = await this.store.readBlob(photoId);
      if (!blob) throw notFound();
      const bytes = new Uint8Array(blob.bytes.slice(0));
      const last = bytes.length - 1;
      bytes[last] = bytes[last]! ^ 0x01;
      await this.store.writeBlob(photoId, { bytes: bytes.buffer, mime: blob.mime });
    });
  }

  async demoReset(): Promise<void> {
    await this.exclusive(async (state) => {
      Object.assign(state, await seedState(this.store));
    });
    this.urls.clear();
  }
}

function sealedData(state: DState, insp: DInspection): SealedData {
  const property = state.properties.find((p) => p.id === insp.property_id);
  return {
    pdf_sha256: insp.seal!.pdf_sha256,
    sealed_at: insp.seal!.sealed_at,
    property: {
      address: property?.address ?? '',
      reference: property?.reference ?? '',
      contract_start: property?.contract_start ?? '',
      deposit_cents: property?.deposit_cents ?? 0,
    },
  };
}

function recordsOf(state: DState, insp: DInspection): Records {
  // La baja en la demo deja al usuario sin contraseña.
  const anonymized = (id: string) => state.users.find((u) => u.id === id)?.password_hash === '';
  return {
    property_id: insp.property_id,
    kind: insp.kind,
    photos: insp.photos.map((p) => ({
      photo_id: p.id,
      sha256_original: p.sha256_original,
      width: p.width,
      height: p.height,
      size_bytes: p.size_bytes,
      mime: p.mime,
      created_at: p.created_at,
    })),
    comments: insp.comments.map((c) => ({
      comment_id: c.id,
      element_id: c.element_id,
      user_id: c.user_id,
      text: c.text,
      created_at: c.created_at,
    })),
    signatures: insp.signatures.map((s) => ({
      role: s.role,
      user_id: s.user_id,
      signed_at: s.signed_at,
      full_name: s.full_name,
      nonce: s.nonce,
      anonymized: anonymized(s.user_id),
    })),
  };
}

/** Cadena íntegra, raíz igual a la del sello y HMAC válido para los datos actuales. */
async function authenticSeal(state: DState, insp: DInspection): Promise<boolean> {
  if (!insp.seal || (await verifyChain(insp.id, insp.events)).length > 0) return false;
  try {
    const root = await rootHash(insp.id, insp.events.length, insp.events.at(-1)!.hash, livePhotos(insp.events));
    const mac = await sealMac(SEAL_KEY, root, sealedData(state, insp));
    return root === insp.seal.root_hash && mac === insp.seal.root_mac;
  } catch (error) {
    if (!(error instanceof CanonicalError)) throw error;
    console.warn('Sello no verificable', error);
    return false;
  }
}

async function matchesDemoPdf(bytes: ArrayBuffer): Promise<boolean> {
  try {
    const res = await fetch('demo/entrada.pdf');
    if (!res.ok || !res.headers.get('content-type')?.includes('pdf')) return false;
    return (await sha256Hex(await res.arrayBuffer())) === (await sha256Hex(bytes));
  } catch (error) {
    console.warn('No se pudo leer el PDF de ejemplo', error);
    return false;
  }
}

function assertOpen(insp: DInspection): void {
  if (insp.status === 'CERRADA') {
    throw new ApiError(409, 'INSPECTION_SEALED', 'La inspección está cerrada y no admite cambios.');
  }
}

function findElement(insp: DInspection, id: string) {
  const found = insp.rooms.flatMap((r) => r.elements).find((e) => e.element_id === id);
  if (!found) throw notFound();
  return found;
}

function progress(insp: DInspection) {
  const all = insp.rooms.flatMap((r) => r.elements);
  return { done: all.filter((e) => e.status !== null).length, total: all.length };
}

function nextSigner(insp: DInspection): Role | null {
  if (insp.status === 'BORRADOR') return 'INQUILINO';
  return insp.status === 'FIRMADA_INQUILINO' ? 'CASERO' : null;
}

function commentOut(state: DState, insp: DInspection, c: DInspection['comments'][number]): CommentOut {
  const property = state.properties.find((p) => p.id === insp.property_id);
  const members = [...(property?.members ?? []), ...(property?.former ?? [])];
  return {
    id: c.id,
    element_id: c.element_id,
    text: c.text,
    created_at: c.created_at,
    author_role: members.find((m) => m.user_id === c.user_id)?.role ?? 'INQUILINO',
  };
}

function verifyUrl(id: string, root: string): string {
  const base = globalThis.location ? `${globalThis.location.origin}${globalThis.location.pathname}` : '';
  return `${base}#/verify/${id}?r=${root}`;
}

function buildRooms(templateKey: string | undefined): CreatedRoom[] | null {
  const data = templatesJson as TemplatesOut;
  const template = data.templates.find((t) => t.key === templateKey);
  if (!template) return null;
  const counters = new Map<string, number>();
  return template.rooms.map((key, index) => {
    const type = data.room_types[key]!;
    const n = (counters.get(key) ?? 0) + 1;
    counters.set(key, n);
    return {
      room_id: crypto.randomUUID(),
      template_key: key,
      name: type.numbered ? `${type.name.es} ${n}` : type.name.es,
      position: index + 1,
      elements: type.elements.map((e, i) => ({ element_id: crypto.randomUUID(), name: e.name.es, position: i + 1 })),
    };
  });
}
