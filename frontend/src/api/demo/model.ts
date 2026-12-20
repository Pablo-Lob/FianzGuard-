import type { StoredEvent } from '../../domain/chain.ts';
import type { StateRoom } from '../../domain/seal.ts';
import type { InspectionKind, InspectionStatus, Role } from '../types.ts';

export interface DUser {
  id: string;
  email: string;
  display_name: string;
  password_hash: string;
}
export interface DProperty {
  id: string;
  address: string;
  reference: string;
  contract_start: string;
  deposit_cents: number;
  members: { user_id: string; role: Role }[];
  /** Quienes se dieron de baja: su papel se sigue mostrando en lo que aportaron. */
  former?: { user_id: string; role: Role }[];
}
export interface DPhoto {
  id: string;
  element_id: string;
  sha256_original: string;
  sha256_stored: string;
  width: number;
  height: number;
  size_bytes: number;
  mime: string;
  created_at: string;
}
export interface DSignature {
  role: Role;
  user_id: string;
  full_name: string | null;
  nonce: string | null;
  signed_at: string;
}
export interface DRoom extends StateRoom {
  template_key: string;
}
export interface DSeal {
  root_hash: string;
  root_mac: string;
  event_count: number;
  photo_count: number;
  sealed_at: string;
  pdf_sha256: string;
}
export interface DInspection {
  id: string;
  property_id: string;
  kind: InspectionKind;
  status: InspectionStatus;
  based_on: string | null;
  created_at: string;
  closed_at: string | null;
  version: number;
  events: StoredEvent[];
  rooms: DRoom[];
  photos: DPhoto[];
  signatures: DSignature[];
  comments: { id: string; element_id: string | null; user_id: string; text: string; created_at: string }[];
  seal: DSeal | null;
}
export interface DState {
  users: DUser[];
  properties: DProperty[];
  inspections: DInspection[];
  invitations: {
    token_hash: string;
    property_id: string;
    role: Role;
    inviter_id: string;
    expires_at: string;
    used: boolean;
  }[];
}
