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
| `landing/**` | diseno-web | solo lectura; el diálogo de cuenta habla con el backend (ver «Landing») |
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
Firma con motor externo (opcional, apagada): `FG_SWH_ENABLED` y el resto de `FG_SWH_*`; ver `docs/adr/0012-firma-con-motor-externo.md` y `docker-compose.yml`.
Frontend: `VITE_API_MODE` (`http` | `demo`), `VITE_API_BASE_URL` (por defecto `/api`).
Límites del backend (opcionales): `FG_LOGIN_MAX_FAILURES` (5 por correo), `FG_LOGIN_IP_MAX_FAILURES` (30 por IP),
`FG_LOGIN_LOCKOUT_SECONDS` (900), `FG_REGISTER_MAX_PER_HOUR` (20 por IP), `FG_VERIFY_MAX_PER_MINUTE` (60 por IP).
Los contadores viven en memoria de un solo proceso; detrás de un proxy la IP sería la del proxy.

## Landing (`landing/`)
Una sola página (`index.html`) con GSAP 3.12 + ScrollTrigger, Phosphor Icons y Bricolage Grotesque, Hanken Grotesk
y JetBrains Mono por CDN. Se sirve con cualquier servidor estático (`python -m http.server` desde `landing/`).
- Paleta fija en `:root` (terracota `#BB4724`, fondo `#FFF9F1`...). Sin rayas largas en los textos, español de España.
- El diálogo de cuenta llama de verdad a `/auth/register` y `/auth/login`. Direcciones por defecto
  `http://localhost:8000/api` y `http://localhost:5173/`; en despliegue se fijan con `data-api` y `data-app` en `<html>`.
  El origen de la landing debe estar en `FG_CORS_ORIGINS`. La contraseña pide 10 caracteres, como el backend.
- La landing no guarda la sesión: solo escribe `fg-token` en `sessionStorage` si la app está en su mismo origen.
- Integración: `frontend/public/bienvenida/` es una COPIA de `landing/` con `data-api="/api"` y `data-app="../#/viviendas"`
  (mismo origen, la sesión pasa sola). La ruta `/` de la app redirige siempre a `bienvenida/index.html`; en modo demo añade
  `?demo=1`: el diálogo de cuenta no llama a la API y «Abrir la aplicación» lleva a `#/demo`, que entra con la cuenta de
  Lucía. Si cambias `landing/`, vuelve a copiarla y conserva esos atributos y el bloque `DEMO`.
- El diálogo de contacto y «¿Has olvidado la contraseña?» siguen siendo demostración (no hay endpoint).
- Trampas de GSAP: no uses `scroll-behavior:smooth` en CSS (rompe ScrollTrigger; el scroll de anclas va por JS) y crea
  los triggers de lo que va después del recorrido horizontal de «Cómo funciona» DESPUÉS de crear ese pin.
- La foto de los cajones es de Chris Lattuada (CC BY 2.0); el crédito del pie no se quita.

## Decisiones aparcadas
- **Firma con un motor externo por API** (aparcada por el usuario, no empezar sin su visto bueno). Hoy la «firma» es
  nombre + casilla + trazo y el sello HMAC propio (ADR-0003/0006). Propuesta: adaptador `SigningProvider` con doble
  para tests y modo demo, firmar el PDF del informe, estado `PENDIENTE_FIRMA`, reintentos con idempotencia propia,
  un ADR nuevo y paso por `legal` y `seguridad-senior` (nombre y correo de los firmantes viajarían a un tercero).
- **Sin hacer, por decisión del usuario:** revocación de JWT (cambio de contraseña y cierre de sesión) y cuota de
  almacenamiento por cuenta. Siguen listadas en `docs/limitaciones.md`.
- **Frontend pendiente:** mostrar el 429 `RATE_LIMITED` con el tiempo de `Retry-After` en login, registro y verificación.

## Repositorios
`origin` es `Pablo-Lob/FianzGuard-` (el entregable nuevo). `universidad` es el repositorio original de la entrega
(`Pablo-Lob/FianzaGuard`); no se toca. Antes de subir, comprobar que no hay secretos (`.env` está ignorado).

## Documentación clave
- `docs/architecture/hashing.md` — formato canónico v1, cadena, raíz, verificación.
- `docs/architecture/api.md` — contrato REST, DTO, errores e interfaz `Api` común HttpApi/DemoApi.
- `docs/adr/` — decisiones. `docs/planificacion.md` — planificación simulada en 4 iteraciones.
