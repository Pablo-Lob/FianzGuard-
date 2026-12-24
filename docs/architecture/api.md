# Contrato de la API v1

Base: `/api`. JSON en UTF-8. Autenticación: `Authorization: Bearer <JWT>` (HS256, 60 min, `sub` = id
de usuario). Ids: UUID v4 en texto. Fechas: `YYYY-MM-DDTHH:MM:SS.mmmZ`. Dinero: céntimos (entero).
El OpenAPI generado por FastAPI en `/docs` debe coincidir con este documento; si difieren, manda este
documento y se corrige el código (o se cambia aquí con aviso a ambos carriles).

## Errores
Formato único para todos los errores (incluidos los 422 de validación):
```json
{ "code": "INSPECTION_SEALED", "message": "La inspección está cerrada y no admite cambios.", "fields": null }
```
`fields` solo en 422: `[{ "field": "deposit_cents", "message": "..." }]`. Nunca se filtran trazas.

| HTTP | `code` | Cuándo |
|---|---|---|
| 400 | `INVALID_FILE` | Tipo real (magic bytes) no JPEG/PNG/WebP o imagen ilegible |
| 401 | `UNAUTHORIZED` | Sin token, token inválido o caducado; login incorrecto (`INVALID_CREDENTIALS`) |
| 404 | `NOT_FOUND` | No existe **o no eres miembro** (aislamiento: nunca 403 por recursos ajenos) |
| 409 | `INSPECTION_SEALED` | Escritura sobre una inspección `CERRADA` |
| 409 | `INVALID_STATE` | Transición no permitida (firmar fuera de turno, cerrar sin ambas firmas, SALIDA sin ENTRADA cerrada, ya existe ese tipo) |
| 409 | `EMAIL_TAKEN`, `ROLE_TAKEN`, `INVITATION_USED` | Duplicados / invitación ya usada |
| 409 | `VERSION_CONFLICT` | `version` enviada no coincide (bloqueo optimista) |
| 410 | `INVITATION_EXPIRED` | Invitación caducada |
| 413 | `FILE_TOO_LARGE` | Más de `FG_MAX_UPLOAD_MB` |
| 429 | `RATE_LIMITED` | Demasiados fallos de inicio de sesión, registros o consultas de verificación pública; cabecera `Retry-After` en segundos |
| 422 | `VALIDATION_ERROR` | Pydantic |

## Endpoints
| Método y ruta | Auth | Cuerpo → Respuesta |
|---|---|---|
| `GET /health` | no | `{status:"ok"}` |
| `POST /auth/register` | no | `RegisterIn` → 201 `AuthOut` |
| `POST /auth/login` | no | `LoginIn` → `AuthOut` |
| `GET /me` | sí | `UserOut` |
| `DELETE /me` | sí | `{password}` → 204 (ver «Baja de cuenta») |
| `GET /templates` | no | `TemplatesOut` (`shared/templates.json` completo) |
| `GET /properties` | sí | `PropertySummary[]` |
| `POST /properties` | sí | `PropertyIn` → 201 `PropertyDetail` |
| `GET /properties/{id}` | sí | `PropertyDetail` |
| `POST /properties/{id}/invitations` | sí | — → 201 `InvitationOut` (para el rol que falta) |
| `GET /invitations/{token}` | no | `InvitationPreview` |
| `POST /invitations/{token}/accept` | sí | — → `PropertyDetail` |
| `POST /properties/{id}/inspections` | sí | `InspectionIn` → 201 `InspectionDetail` |
| `GET /inspections/{id}` | sí | `InspectionDetail` |
| `PATCH /inspections/{id}/elements/{element_id}` | sí | `ElementPatch` → `ElementOut` |
| `POST /inspections/{id}/elements/{element_id}/photos` | sí | multipart `file` → 201 `PhotoOut` |
| `DELETE /inspections/{id}/photos/{photo_id}` | sí | 204 (evento `FOTO_RETIRADA`) |
| `GET /files/photos/{photo_id}?variant=thumb|full&exp=&sig=` | URL firmada | imagen |
| `POST /inspections/{id}/comments` | sí | `CommentIn` → 201 `CommentOut` |
| `POST /inspections/{id}/sign` | sí | `SignIn` → `InspectionDetail` |
| `POST /inspections/{id}/close` | sí | — → `SealOut` |
| `GET /inspections/{id}/events` | sí | `EventOut[]` |
| `GET /files/reports/{id}.pdf?exp=&sig=` | URL firmada | PDF (marca de agua "BORRADOR" si no está cerrada) |
| `GET /inspections/{exit_id}/comparison` | sí | `ComparisonOut` |
| `GET /public/verify/{id}?r=<root>` | no | `VerifyOut` |
| `POST /public/verify/{id}/photo` | no | multipart `file` → `PhotoCheckOut` |
| `POST /public/verify/{id}/pdf` | no | multipart `file` → `PdfCheckOut` |

Las URL de imágenes y PDF van firmadas (`exp` = epoch en s, `sig` = HMAC-SHA256 con
`FG_URL_SIGNING_KEY` de `ruta|exp`, validez 10 min) para poder usarlas en `<img>` y `<a download>`.
Los DTO de detalle devuelven ya la URL firmada.

## Reglas de negocio
- Un `INQUILINO` y un `CASERO` por vivienda. Quien crea la vivienda elige su rol; la invitación es para el otro.
- Invitación: token aleatorio de 32 bytes (base64url) solo en la URL; en BD su SHA-256; 7 días; un uso.
- ENTRADA desde plantilla; SALIDA solo si la ENTRADA está `CERRADA`, copia estancias y elementos.
- Ambas partes editan en `BORRADOR`. Firma: primero `INQUILINO` (→ `FIRMADA_INQUILINO`), después
  `CASERO` (→ `FIRMADA_AMBOS`). Editar, añadir/retirar foto con alguna firma → evento
  `FIRMAS_REINICIADAS`, vuelve a `BORRADOR`. Los comentarios no reinician firmas.
- `version` (bloqueo optimista) empieza en 1 y sube exactamente 1 con cada escritura aceptada que
  cambia contenido o estado: `PATCH` de elemento (aunque no cambie el valor), añadir o retirar foto,
  firmar y cerrar. El reinicio de firmas va incluido en la escritura que lo provoca (no suma aparte).
  Los comentarios **no** suben `version`. La envían `ElementPatch` y `SignIn`; si no es la vigente se
  responde 409 `VERSION_CONFLICT` (nadie firma contenido que no ha visto).
- Cerrar (cualquiera de las partes) solo en `FIRMADA_AMBOS`: evento `CERRADA`, sello y PDF guardado.
- Baja de cuenta: un borrador se borra solo si todos sus eventos son de quien se va. Si la otra parte
  ha aportado algo se conserva, se anulan sus firmas y, si la vivienda no tiene nada sellado, quien se
  va deja de ser miembro. En lo sellado se anonimiza. Sin miembros, la vivienda se borra entera.
- Fotos: máx. 10 MB, tipo por magic bytes, re-codificadas sin EXIF, miniatura de 800 px, nombre aleatorio.

## DTO (TypeScript; los modelos Pydantic usan los mismos nombres de campo)
```ts
type Role = 'INQUILINO' | 'CASERO';
type InspectionKind = 'ENTRADA' | 'SALIDA';
type InspectionStatus = 'BORRADOR' | 'FIRMADA_INQUILINO' | 'FIRMADA_AMBOS' | 'CERRADA';
type ElementStatus = 'BUENO' | 'DESGASTE_NORMAL' | 'DANADO' | 'FALTA';

interface RegisterIn { email: string; password: string /* ≥ 10 */; display_name: string /* ≤ 60 */ }
interface LoginIn { email: string; password: string }
interface UserOut { id: string; email: string; display_name: string }
interface AuthOut { access_token: string; token_type: 'bearer'; expires_in: number; user: UserOut }

interface LocalizedText { es: string; en: string }
interface Template { key: string; name: LocalizedText; rooms: string[] /* claves de room_types, puede repetir */ }
interface RoomType { name: LocalizedText; numbered?: boolean /* "Dormitorio 1", "Dormitorio 2"... */; elements: { key: string; name: LocalizedText }[] }
interface TemplatesOut { version: number; templates: Template[]; room_types: Record<string, RoomType> }

interface PropertyIn { address: string; reference: string; contract_start: string /* YYYY-MM-DD */; deposit_cents: number; role: Role }
interface Member { user_id: string; display_name: string; role: Role }
interface InspectionSummary { id: string; kind: InspectionKind; status: InspectionStatus; progress: Progress; created_at: string; closed_at: string | null }
interface PropertySummary { id: string; reference: string; address: string; my_role: Role; entry: InspectionSummary | null; exit: InspectionSummary | null }
interface PropertyDetail extends PropertySummary { contract_start: string; deposit_cents: number; members: Member[] }
interface InvitationOut { token: string; url: string; role: Role; expires_at: string }
interface InvitationPreview { property_reference: string; inviter_name: string; role: Role; expires_at: string }

interface InspectionIn { kind: InspectionKind; template_key?: string /* obligatorio en ENTRADA */ }
interface Progress { done: number; total: number }        // elementos con status != null
interface PhotoOut { id: string; element_id: string; url: string; thumb_url: string; sha256_original: string; sha256_stored: string; width: number; height: number; size_bytes: number; mime: string; created_at: string }
interface ElementOut { id: string; name: string; position: number; status: ElementStatus | null; note: string; photos: PhotoOut[] }
interface RoomOut { id: string; name: string; position: number; template_key: string; elements: ElementOut[] }
interface SignatureOut { role: Role; display_name: string /* "Firmante anonimizado" si procede */; signed_at: string }
interface CommentOut { id: string; element_id: string | null; author_role: Role; text: string; created_at: string }
interface SealOut { root_hash: string; root_mac: string; event_count: number; photo_count: number; sealed_at: string; verify_url: string; pdf_sha256: string }
interface InspectionDetail { id: string; property_id: string; kind: InspectionKind; status: InspectionStatus; based_on: string | null; version: number; progress: Progress; rooms: RoomOut[]; signatures: SignatureOut[]; comments: CommentOut[]; seal: SealOut | null; report_url: string; my_role: Role; next_signer: Role | null }

interface ElementPatch { status: ElementStatus; note: string; version: number }
interface CommentIn { element_id: string | null; text: string }
interface SignIn { full_name: string; accept: true; version: number; drawn_png_base64?: string | null /* PNG de 2000×1000 como máximo */ }

interface EventOut { seq: number; type: string; actor_role: Role | null; at: string; data: Record<string, unknown>; prev_hash: string; hash: string }

type Change = 'EMPEORA' | 'IGUAL' | 'MEJORA' | 'SIN_DATOS';
interface ComparisonItem { room: string; element: string; entry_status: ElementStatus | null; exit_status: ElementStatus | null; change: Change; imputable: boolean /* EMPEORA hacia DANADO o FALTA */; entry_photos: PhotoOut[]; exit_photos: PhotoOut[]; entry_note: string; exit_note: string }
interface ComparisonOut { entry_id: string; exit_id: string; deposit_cents: number; items: ComparisonItem[]; summary: { worsened: number; imputable: number; wear: number } }

type VerifyResult = 'INTEGRO' | 'MANIPULADO' | 'NO_SELLADA';
interface VerifyProblem { code: 'CHAIN_BROKEN' | 'EVENT_HASH' | 'SEQ_GAP' | 'TIME_ORDER' | 'STATE_DIGEST' | 'PHOTO_HASH' | 'PHOTO_MISSING' | 'PHOTO_COUNT' | 'ROOT_MISMATCH' | 'MAC_INVALID' | 'QR_ROOT_MISMATCH'; detail: string; seq?: number; photo_id?: string }
interface VerifyOut { inspection_id: string; kind: InspectionKind; status: InspectionStatus; result: VerifyResult; event_count: number; photo_count: number; root_hash: string | null; sealed_at: string | null; qr_root_matches: boolean | null; problems: VerifyProblem[]; photos: { id: string; sha256_stored: string; ok: boolean }[] }
interface PhotoCheckOut { match: boolean; photo_id: string | null; matched_on: 'ORIGINAL' | 'STORED' | null }
interface PdfCheckOut { match: boolean; method: 'BYTES' | 'ROOT' | null; root_in_pdf: string | null }
```
`PdfCheckOut`: solo `method: 'BYTES'` demuestra que el fichero es el PDF sellado. `ROOT` indica que el
fichero cita la raíz del sello, algo que cualquiera puede escribir en otro PDF; la interfaz lo muestra
como «sin confirmar», nunca como documento auténtico.

La verificación pública no devuelve dirección, nombres ni notas (minimización).

## Interfaz común del front (`frontend/src/api/Api.ts`)
`HttpApi` y `DemoApi` implementan exactamente esto; las páginas solo conocen `Api` (inyectado por
contexto según `VITE_API_MODE`). Los errores se lanzan como `ApiError { status, code, message, fields }`.
```ts
interface Api {
  readonly mode: 'http' | 'demo';
  register(i: RegisterIn): Promise<AuthOut>;
  login(i: LoginIn): Promise<AuthOut>;
  logout(): void;
  me(): Promise<UserOut>;
  deleteAccount(password: string): Promise<void>;
  templates(): Promise<TemplatesOut>;
  listProperties(): Promise<PropertySummary[]>;
  createProperty(i: PropertyIn): Promise<PropertyDetail>;
  getProperty(id: string): Promise<PropertyDetail>;
  createInvitation(propertyId: string): Promise<InvitationOut>;
  previewInvitation(token: string): Promise<InvitationPreview>;
  acceptInvitation(token: string): Promise<PropertyDetail>;
  createInspection(propertyId: string, i: InspectionIn): Promise<InspectionDetail>;
  getInspection(id: string): Promise<InspectionDetail>;
  updateElement(inspectionId: string, elementId: string, p: ElementPatch): Promise<ElementOut>;
  uploadPhoto(inspectionId: string, elementId: string, file: File): Promise<PhotoOut>;
  removePhoto(inspectionId: string, photoId: string): Promise<void>;
  addComment(inspectionId: string, c: CommentIn): Promise<CommentOut>;
  sign(inspectionId: string, s: SignIn): Promise<InspectionDetail>;
  close(inspectionId: string): Promise<SealOut>;
  events(inspectionId: string): Promise<EventOut[]>;
  comparison(exitId: string): Promise<ComparisonOut>;
  verify(inspectionId: string, qrRoot?: string): Promise<VerifyOut>;
  verifyPhoto(inspectionId: string, file: File): Promise<PhotoCheckOut>;
  verifyPdf(inspectionId: string, file: File): Promise<PdfCheckOut>;
  // Solo DemoApi (en HttpApi lanza ApiError 404): para la presentación
  demoTamperPhoto?(photoId: string): Promise<void>;
  demoReset?(): Promise<void>;
}
```
DemoApi: datos en IndexedDB (fotos como Blob), sembrados desde `shared/demo-data.json` y
`shared/demo-photos/`; hashes con WebCrypto; el sello demo usa `seal_key_demo`. Sesión demo: los dos
usuarios del seed con un selector "Ver como inquilina / casero". PDF: para la ENTRADA del seed se sirve
el PDF pregenerado por el back (`frontend/public/demo/entrada.pdf`); para lo creado en demo, informe
HTML imprimible.

## Firma con motor externo (opcional, ADR-0012)
Con `FG_SWH_ENABLED=false` estas rutas responden 404.

| Ruta | Auth | Descripción |
|---|---|---|
| `POST /inspections/{id}/external-signature` | miembro | `{consent_version, others_informed}` → 202 `SignatureRequestOut`. 422 `CONSENT_REQUIRED` sin la versión vigente o sin `others_informed`; 409 si no está sellada o ya enviada; 413 si el PDF supera `FG_SWH_MAX_PDF_MB`; 502 `SIGNING_UNAVAILABLE` si el servicio falla (queda `FALLIDA`; se reintenta con la misma llamada) |
| `GET /inspections/{id}/external-signature` | miembro | Estado; mientras está pendiente consulta al servicio. 404 si no se ha enviado |
| `POST /webhooks/signing` | HMAC en la cabecera `FG_SWH_WEBHOOK_SIGNATURE_HEADER` | Aviso del servicio, 204. 401 si la firma no es válida |
| `GET /files/signed-reports/{id}.pdf` | URL firmada | PDF firmado |

`SignatureRequestOut`: `status`, `consent_version`, `consent_at`, `attempts`, `last_error`, `signed_at`,
`signed_pdf_sha256`, `signed_pdf_url`. Con la integración activa, `POST /inspections/{id}/close?without_internal_signatures=true` admite `BORRADOR`; sin ese parámetro sigue exigiendo ambas firmas.
