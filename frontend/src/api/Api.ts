import type {
  AuthOut,
  CommentIn,
  CommentOut,
  ComparisonOut,
  ElementOut,
  ElementPatch,
  ErrorField,
  EventOut,
  InspectionDetail,
  InspectionIn,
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
  SealOut,
  SignIn,
  TemplatesOut,
  UserOut,
  VerifyOut,
} from './types.ts';

export type ApiMode = 'http' | 'demo';

/** Error único de la API (formato { code, message, fields } de api.md). */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly fields: ErrorField[] | null;

  constructor(status: number, code: string, message: string, fields: ErrorField[] | null = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.fields = fields;
  }
}

/** Interfaz común de HttpApi y DemoApi: las páginas solo conocen esto. */
export interface Api {
  readonly mode: ApiMode;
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
  /** Solo DemoApi (en HttpApi lanza ApiError 404): para la presentación. */
  demoTamperPhoto?(photoId: string): Promise<void>;
  demoReset?(): Promise<void>;
}
