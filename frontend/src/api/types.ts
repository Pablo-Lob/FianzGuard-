// DTO del contrato docs/architecture/api.md (mismos nombres de campo que los modelos Pydantic).

export type Role = 'INQUILINO' | 'CASERO';
export type InspectionKind = 'ENTRADA' | 'SALIDA';
export type InspectionStatus = 'BORRADOR' | 'FIRMADA_INQUILINO' | 'FIRMADA_AMBOS' | 'CERRADA';
export type ElementStatus = 'BUENO' | 'DESGASTE_NORMAL' | 'DANADO' | 'FALTA';

export interface ErrorField {
  field: string;
  message: string;
}

export interface ErrorOut {
  code: string;
  message: string;
  fields: ErrorField[] | null;
}

export interface RegisterIn {
  email: string;
  /** Mínimo 10 caracteres. */
  password: string;
  /** Máximo 60 caracteres. */
  display_name: string;
}
export interface LoginIn {
  email: string;
  password: string;
}
export interface UserOut {
  id: string;
  email: string;
  display_name: string;
}
export interface AuthOut {
  access_token: string;
  token_type: 'bearer';
  expires_in: number;
  user: UserOut;
}

export interface LocalizedText {
  es: string;
  en: string;
}
export interface Template {
  key: string;
  name: LocalizedText;
  /** Claves de room_types; puede repetir. */
  rooms: string[];
}
export interface RoomType {
  name: LocalizedText;
  /** Se numeran: "Dormitorio 1", "Dormitorio 2"... */
  numbered?: boolean;
  elements: { key: string; name: LocalizedText }[];
}
/** GET /templates: shared/templates.json completo. */
export interface TemplatesOut {
  version: number;
  templates: Template[];
  room_types: Record<string, RoomType>;
}

export interface PropertyIn {
  address: string;
  reference: string;
  /** YYYY-MM-DD */
  contract_start: string;
  deposit_cents: number;
  role: Role;
}
export interface Member {
  user_id: string;
  display_name: string;
  role: Role;
}
/** Elementos con status != null sobre el total. */
export interface Progress {
  done: number;
  total: number;
}
export interface InspectionSummary {
  id: string;
  kind: InspectionKind;
  status: InspectionStatus;
  progress: Progress;
  created_at: string;
  closed_at: string | null;
}
export interface PropertySummary {
  id: string;
  reference: string;
  address: string;
  my_role: Role;
  entry: InspectionSummary | null;
  exit: InspectionSummary | null;
}
export interface PropertyDetail extends PropertySummary {
  contract_start: string;
  deposit_cents: number;
  members: Member[];
}
export interface InvitationOut {
  token: string;
  url: string;
  role: Role;
  expires_at: string;
}
export interface InvitationPreview {
  property_reference: string;
  inviter_name: string;
  role: Role;
  expires_at: string;
}

export interface InspectionIn {
  kind: InspectionKind;
  /** Obligatorio en ENTRADA. */
  template_key?: string;
}
export interface PhotoOut {
  id: string;
  element_id: string;
  url: string;
  thumb_url: string;
  sha256_original: string;
  sha256_stored: string;
  width: number;
  height: number;
  size_bytes: number;
  mime: string;
  created_at: string;
}
export interface ElementOut {
  id: string;
  name: string;
  position: number;
  status: ElementStatus | null;
  note: string;
  photos: PhotoOut[];
}
export interface RoomOut {
  id: string;
  name: string;
  position: number;
  template_key: string;
  elements: ElementOut[];
}
export interface SignatureOut {
  role: Role;
  /** "Firmante anonimizado" si procede. */
  display_name: string;
  signed_at: string;
}
export interface CommentOut {
  id: string;
  element_id: string | null;
  author_role: Role;
  text: string;
  created_at: string;
}
export interface SealOut {
  root_hash: string;
  root_mac: string;
  event_count: number;
  photo_count: number;
  sealed_at: string;
  verify_url: string;
  pdf_sha256: string;
}
export interface InspectionDetail {
  id: string;
  property_id: string;
  kind: InspectionKind;
  status: InspectionStatus;
  based_on: string | null;
  version: number;
  progress: Progress;
  rooms: RoomOut[];
  signatures: SignatureOut[];
  comments: CommentOut[];
  seal: SealOut | null;
  report_url: string;
  my_role: Role;
  next_signer: Role | null;
}

export interface ElementPatch {
  status: ElementStatus;
  note: string;
  version: number;
}
export interface CommentIn {
  element_id: string | null;
  text: string;
}
export interface SignIn {
  full_name: string;
  accept: true;
  /** version de la inspección que el firmante tiene delante. */
  version: number;
  drawn_png_base64?: string | null;
}

export interface EventOut {
  seq: number;
  type: string;
  actor_role: Role | null;
  at: string;
  data: Record<string, unknown>;
  prev_hash: string;
  hash: string;
}

export type Change = 'EMPEORA' | 'IGUAL' | 'MEJORA' | 'SIN_DATOS';
export interface ComparisonItem {
  room: string;
  element: string;
  entry_status: ElementStatus | null;
  exit_status: ElementStatus | null;
  change: Change;
  /** EMPEORA hacia DANADO o FALTA. */
  imputable: boolean;
  entry_photos: PhotoOut[];
  exit_photos: PhotoOut[];
  entry_note: string;
  exit_note: string;
}
export interface ComparisonOut {
  entry_id: string;
  exit_id: string;
  deposit_cents: number;
  items: ComparisonItem[];
  summary: { worsened: number; imputable: number; wear: number };
}

export type VerifyResult = 'INTEGRO' | 'MANIPULADO' | 'NO_SELLADA';
export type VerifyProblemCode =
  | 'CHAIN_BROKEN'
  | 'EVENT_HASH'
  | 'SEQ_GAP'
  | 'TIME_ORDER'
  | 'STATE_DIGEST'
  | 'PHOTO_HASH'
  | 'PHOTO_MISSING'
  | 'PHOTO_COUNT'
  | 'ROOT_MISMATCH'
  | 'MAC_INVALID'
  | 'QR_ROOT_MISMATCH';
export interface VerifyProblem {
  code: VerifyProblemCode;
  detail: string;
  seq?: number;
  photo_id?: string;
}
export interface VerifyOut {
  inspection_id: string;
  kind: InspectionKind;
  status: InspectionStatus;
  result: VerifyResult;
  event_count: number;
  photo_count: number;
  root_hash: string | null;
  sealed_at: string | null;
  qr_root_matches: boolean | null;
  problems: VerifyProblem[];
  photos: { id: string; sha256_stored: string; ok: boolean }[];
}
export interface PhotoCheckOut {
  match: boolean;
  photo_id: string | null;
  matched_on: 'ORIGINAL' | 'STORED' | null;
}
export interface PdfCheckOut {
  match: boolean;
  method: 'BYTES' | 'ROOT' | null;
  root_in_pdf: string | null;
}
