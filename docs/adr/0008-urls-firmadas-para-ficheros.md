# ADR-0008 — URLs firmadas para imágenes y PDF

- Estado: aceptado (2026-12-20)
- Contexto: `<img>` y `<a download>` no envían la cabecera `Authorization`.
- Decisión: la API devuelve URLs con `exp` y `sig = HMAC(FG_URL_SIGNING_KEY, ruta|exp)`, válidas 10 min,
  generadas solo para miembros. Sin `sig` válida: 404.
