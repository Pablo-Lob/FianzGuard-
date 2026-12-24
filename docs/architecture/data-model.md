# Modelo de datos

```mermaid
erDiagram
  users ||--o{ property_members : participa
  properties ||--o{ property_members : tiene
  properties ||--o{ inspections : tiene
  properties ||--o{ invitations : emite
  inspections ||--o{ rooms : contiene
  rooms ||--o{ elements : contiene
  elements ||--o{ photos : tiene
  inspections ||--o{ audit_events : registra
  inspections ||--o{ signatures : recibe
  signatures ||--o| signer_pii : identifica
  inspections ||--o{ comments : recibe
  inspections ||--o| seals : sella
  inspections |o--o| inspections : "based_on (SALIDA → ENTRADA)"
```

| Tabla | Campos | Restricciones |
|---|---|---|
| users | id, email, password_hash (Argon2id), display_name, created_at, anonymized_at | email único en minúsculas |
| properties | id, address (≤200), reference (≤80), contract_start, deposit_cents, created_by, created_at | deposit_cents ≥ 0 |
| property_members | property_id, user_id, role | PK (property_id, user_id); UNIQUE (property_id, role) |
| inspections | id, property_id, kind, status, based_on_id, created_by, created_at, closed_at, version | UNIQUE (property_id, kind) |
| rooms | id, inspection_id, template_key, name, position | UNIQUE (inspection_id, position) |
| elements | id, room_id, name, position, status (nulo = sin revisar), note (≤1000), updated_at | UNIQUE (room_id, position) |
| photos | id, inspection_id, element_id, storage_key, thumb_key, mime, size_bytes, width, height, sha256_original, sha256_stored, created_at, uploaded_by, removed | storage_key aleatorio y único |
| audit_events | id, inspection_id, seq, type, actor_id, occurred_at, payload (texto canónico), prev_hash, hash | UNIQUE (inspection_id, seq), UNIQUE (hash); triggers: UPDATE siempre prohibido; DELETE solo prohibido si la inspección está `CERRADA` |
| signatures | id, inspection_id, user_id, role, signed_at, event_seq, name_commit, drawn_key | UNIQUE (inspection_id, role) |
| signer_pii | signature_id, full_name, nonce | se borra al anonimizar |
| comments | id, inspection_id, element_id, user_id, text (≤1000), created_at | — |
| invitations | id, property_id, role, token_hash, created_by, expires_at, used_at, used_by | token_hash único; un uso (`UPDATE … WHERE used_at IS NULL`) |
| seals | inspection_id, root_hash, root_mac, event_count, photo_count, state_digest, sealed_at, pdf_key, pdf_sha256 | PK inspection_id |

Los triggers protegen lo sellado: en una inspección `CERRADA` no se puede modificar ni borrar la fila
ni sus eventos. Los eventos de un borrador sí se pueden borrar (baja de cuenta, ADR-0005); nunca
modificar.

`actor_id` y `user_id` en tablas selladas no tienen `ON DELETE CASCADE`: los usuarios se anonimizan, no se borran.

## Firma con motor externo (ADR-0012)
| Tabla | Columnas | Notas |
|---|---|---|
| signature_requests | id, inspection_id, requested_by, status, external_token, pdf_sha256_sent, consent_version, consent_at, others_informed, attempts, round, last_error, polled_at, signed_pdf_key, signed_pdf_sha256, signed_mac, signed_at, created_at, updated_at | UNIQUE(inspection_id); fuera de la cadena y del sello; la baja de cuenta anula `signed_pdf_key` |
| signature_consents | id, signature_request_id, user_id, version, others_informed, accepted_at | Solo inserción (triggers); un registro por envío |
