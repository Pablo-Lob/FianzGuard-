# ADR-0004 — Fotos: solo copia saneada y dos hashes

- Estado: aceptado (2026-12-20)
- Contexto: la especificación pide el SHA-256 del original y a la vez eliminar la geolocalización (RGPD).
- Decisión: se calcula `sha256_original` del fichero recibido, se re-codifica sin EXIF (orientación ya
  aplicada) y se guarda solo esa copia con `sha256_stored`, más una miniatura de 800 px. El original
  con GPS no se conserva. Verificar una foto subida compara con ambos hashes.
- Consecuencias: la verificación de integridad recalcula `sha256_stored` desde el disco.
