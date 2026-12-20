# ADR-0002 — Formato canónico v1 y cadena de eventos

- Estado: aceptado (2026-12-20)
- Contexto: el hash debe dar lo mismo en Python (servidor) y en TypeScript (modo demo).
- Decisión: subconjunto estricto de RFC 8785 (claves `[a-z_0-9]` ordenadas, sin floats, NFC, sin
  controles) y hash con prefijos de dominio y `prev_hash` de longitud fija. Génesis ligada al id de la
  inspección. Detalle en `docs/architecture/hashing.md`; vectores calculados por la implementación de
  referencia y comprobados de forma independiente en Node.
- Alternativas: JCS completo (floats y claves arbitrarias: más superficie de discrepancia); CBOR
  (sin librería estándar en el navegador).
- Consecuencias: tabla `audit_events` append-only con trigger; cambios de formato = `v` nuevo.
