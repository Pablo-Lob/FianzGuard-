# ADR-0009 — Validación estricta del formato canónico

- Estado: aceptado (2026-12-20)
- Contexto: la implementación de referencia usaba `re.match` con `^…$`, que acepta un `\n` final en claves,
  marcas de tiempo y `prev_hash`; en Python `\d` admite además dígitos no ASCII. TypeScript los rechaza.
- Decisión: coincidencia de la cadena completa y `[0-9]`. Los vectores `invalid*` y `verify` de
  `shared/hash-vectors.json` fijan rechazos y códigos de verificación para ambos lenguajes.
- Consecuencias: el formato sigue siendo `v` = 1; ningún hash existente cambia.
