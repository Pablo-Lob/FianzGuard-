# Secuencias de firma, sellado y verificación

Corresponden al modo `http`. El detalle de los hashes está en [`hashing.md`](hashing.md).

## Firma y sellado

```mermaid
sequenceDiagram
  actor I as Inquilino
  actor C as Casero
  participant API as API
  participant DB as Base de datos
  participant FS as Disco

  I->>API: POST /inspections/{id}/sign (nombre, accept, version)
  API->>API: Comprueba versión y turno
  API->>DB: Evento FIRMADA (name_commit) + signer_pii
  API-->>I: FIRMADA_INQUILINO
  C->>API: POST /inspections/{id}/sign
  API->>DB: Evento FIRMADA
  API-->>C: FIRMADA_AMBOS
  C->>API: POST /inspections/{id}/close
  API->>DB: state_digest desde las tablas
  API->>DB: Evento CERRADA (state_digest, photo_count)
  API->>API: root = SHA256(último hash, nº de eventos, fotos)
  API->>API: root_mac = HMAC-SHA256(FG_SEAL_KEY, root + pdf_sha256 + fecha + vivienda)
  API->>FS: PDF con raíz y QR
  API->>DB: seals (root_hash, root_mac, pdf_sha256) y estado CERRADA
  API-->>C: SealOut (raíz y enlace de verificación)
```

Cierra cualquiera de las dos partes. Si `version` no coincide, la firma responde 409
`VERSION_CONFLICT`.

## Verificación pública

```mermaid
sequenceDiagram
  actor T as Tercero (sin cuenta)
  participant API as API
  participant DB as Base de datos
  participant FS as Disco

  T->>API: GET /public/verify/{id}?r=raíz del QR
  API->>DB: Sello, eventos, estancias, elementos y fotos
  API->>FS: Lee cada foto y calcula su SHA-256
  API->>API: 1. seq, prev_hash, fechas y hash de cada evento
  API->>API: 2. state_digest recalculado = el de CERRADA
  API->>API: 3. Fotos en disco = sha256_stored y photo_count
  API->>API: 4. root recalculada = la sellada, HMAC válido, = ?r=
  API-->>T: INTEGRO, MANIPULADO (con problemas) o NO_SELLADA
  T->>API: POST /public/verify/{id}/pdf (fichero)
  API-->>T: BYTES (hash del PDF sellado), ROOT (solo cita la raíz) o nada
```

La respuesta no incluye dirección, nombres ni notas.
