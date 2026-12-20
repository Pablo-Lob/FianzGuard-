# Instrucciones para F4 (despliegue, CI y e2e)

## Docker
- Contexto de construcción: la **raíz del repo**. El back lee `shared/` en ejecución (`templates.json`,
  seed) y el front lo importa al compilar en demo y en los tests.
- Imagen del back: conservar `backend/` y `shared/` como hermanos (p. ej. `/srv/backend`, `/srv/shared`)
  o fijar `FG_SHARED_DIR`. Volumen para `FG_STORAGE_DIR`, con permisos para el usuario sin privilegios.
- Front: `npm ci && npm run build` y servir `dist/` con nginx, con `/api` hacia el back y
  `client_max_body_size 11m`.

## Compose con postgres
- `FG_ENV=prod` y los secretos con `${VAR:?}`, **sin valores por defecto**: `FG_JWT_SECRET`,
  `FG_SEAL_KEY`, `FG_URL_SIGNING_KEY` (32+ caracteres; `dev-only-*` se rechaza) y la contraseña de postgres.
- `FG_DATABASE_URL=postgresql+psycopg://...`, `FG_PUBLIC_BASE_URL` (enlaces y QR) y `FG_CORS_ORIGINS`.
- `python -m app.seed` se niega a ejecutarse con `FG_ENV=prod`: no lo pongas en el arranque de producción.
- Los triggers de PostgreSQL no se han probado contra un PostgreSQL real: comprobar que no se puede
  modificar ni borrar un evento sellado y que la baja de cuenta sigue funcionando.

## CI
Los comandos de `CLAUDE.md`, tal cual: `ruff check`, `ruff format --check`, `pytest -q`;
`npm ci`, `typecheck`, `test`, `build`, `build:demo`. Añadir un trabajo con el e2e.

## e2e (Playwright, en `e2e/`)
1. Dos páginas con sesiones distintas (en modo http el token va en `sessionStorage`).
2. Registro, vivienda, invitación (esperar a «Entra o crea una cuenta» antes de pulsar «Entrar»),
   recorrido con 2 fotos de `shared/demo-photos/`, firma de ambas partes, cierre.
3. Firmar con la pantalla desactualizada: debe salir el aviso 409 y recargar.
4. Descargar el PDF y subirlo («Documento auténtico»); añadirle bytes («Sin confirmar»).
5. Manipulación: cambiar el último byte de la copia de una foto en `FG_STORAGE_DIR/photos`
   (`photos.storage_key`), recargar la verificación y esperar «Manipulada» y `PHOTO_HASH`.
6. Lo mismo en modo demo a 360 px con «Simular manipulación».
7. Capturas de portada, recorrido, firma, sellada, informe, comparativa y manipulada; comprobar que
   `scrollWidth` no pasa de 360.

## Makefile y make.ps1
Mismos objetivos en los dos: `install`, `lint`, `test`, `build`, `seed`, `dev`, `e2e`, `up`, `down`.
