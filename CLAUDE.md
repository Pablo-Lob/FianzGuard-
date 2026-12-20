# FianzaGuard — instrucciones para agentes

MVP del Capstone (Ingeniería Informática, UAX). Web app móvil primero para documentar el estado de
una vivienda a la entrada y a la salida con fotos y generar un informe tamper-evident.
FianzaGuard **no da asesoramiento legal**: genera pruebas ordenadas, fechadas y verificables.

## Reglas duras
- Español de España en textos, docs y comentarios (tú/vosotros). Identificadores de código en inglés;
  valores de enumeraciones de dominio en español y ASCII (`ENTRADA`, `DANADO`, `INQUILINO`...).
- Commits pequeños con prefijo `feat:`, `fix:`, `test:`, `docs:`, `chore:`. **Fechas reales**: nunca
  se reescriben fechas de commits ni de registros. **Nada de push**: el remoto lo gestiona el usuario.
- No se avanza de fase con tests en rojo. Nada de `except: pass` ni `.catch(() => {})` silenciosos.
- El formato canónico y los hashes los fija `docs/architecture/hashing.md`. Cualquier cambio exige
  regenerar `shared/` con `python shared/tools/gen_shared.py`, un ADR nuevo y avisar a ambos carriles.
- Notas y comentarios son texto libre que entra en la cadena de auditoría y **no se puede borrar**
  tras sellar: la UI debe avisar de que no se escriban datos personales (ADR-0005).

## Propiedad de ficheros (para que los carriles no se pisen)
| Ruta | Dueño | Los demás |
|---|---|---|
| `backend/**` | Carril A (backend) | solo lectura |
| `frontend/**` | Carril B (frontend) | solo lectura |
| `e2e/**` | qa-senior | solo lectura |
| `shared/**`, `docs/**`, `CLAUDE.md` | qa-senior (orquestador) | solo lectura; cambios se piden al orquestador |
| `Dockerfile`, `docker-compose.yml`, `.github/**`, `Makefile`, `make.ps1` | Carril A en F4 | — |

Si un carril necesita algo fuera de su carpeta, lo pide en su informe; no lo edita.

## Versiones fijadas
- Python 3.12+ (se desarrolla con 3.13). Dependencias en `backend/pyproject.toml`.
- Node 24, npm 11. Dependencias en `frontend/package.json` y `e2e/package.json`.
- TypeScript 5.9 (no 7.x: evitamos sorpresas del compilador nuevo a un día de la entrega).

## Comandos (nombres fijos; CI y Makefile los usan tal cual)
Backend, desde `backend/`:
- `python -m pip install -e ".[dev]"`
- `python -m ruff check .` y `python -m ruff format --check .`
- `python -m pytest -q` (la configuración incluye `--cov=app --cov-fail-under=80`)
- `python -m app.seed` (carga `shared/demo-data.json`)
- `python -m uvicorn app.main:app --reload --port 8000` (OpenAPI en `/docs`)

Frontend, desde `frontend/`:
- `npm ci`, `npm run dev` (5173), `npm run test` (Vitest, una pasada), `npm run typecheck`,
  `npm run build`, `npm run preview` (4173). Modo demo: `npm run dev:demo` / `npm run build:demo`.

E2E, desde `e2e/`: `npm ci`, `npx playwright install chromium`, `npm test`.

## Variables de entorno
Backend (prefijo `FG_`): `FG_DATABASE_URL` (por defecto `sqlite:///./data/fianzaguard.db`),
`FG_JWT_SECRET`, `FG_SEAL_KEY`, `FG_URL_SIGNING_KEY`, `FG_STORAGE_DIR` (por defecto `./data/uploads`),
`FG_CORS_ORIGINS` (lista separada por comas), `FG_PUBLIC_BASE_URL` (para el QR), `FG_MAX_UPLOAD_MB=10`,
`FG_ENV` (`dev` | `test` | `prod`; en `prod` los secretos son obligatorios y no hay valores por defecto).
Frontend: `VITE_API_MODE` (`http` | `demo`), `VITE_API_BASE_URL` (por defecto `/api`).

## Documentación clave
- `docs/architecture/hashing.md` — formato canónico v1, cadena, raíz, verificación.
- `docs/architecture/api.md` — contrato REST, DTO, errores e interfaz `Api` común HttpApi/DemoApi.
- `docs/adr/` — decisiones. `docs/planificacion.md` — planificación simulada en 4 iteraciones.
