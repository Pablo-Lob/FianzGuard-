# ADR-0003 — Anclas del sello: HMAC del servidor + raíz impresa en PDF/QR

- Estado: aceptado (2026-12-20)
- Contexto: una cadena de hashes por sí sola no resiste a quien reescribe toda la BD.
- Decisión: al cerrar se calcula `root` (último evento + fotos + nº de eventos) y `root_mac` con
  `FG_SEAL_KEY`. El `root` se imprime en el PDF y va en el QR; cada parte conserva su copia.
- Limitación conocida: quien tenga la BD **y** la clave puede rehacer el sello, pero no los PDF ya
  entregados. Trabajo futuro: sellado de tiempo RFC 3161 o firma Ed25519 publicable.
