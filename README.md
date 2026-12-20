# FianzaGuard

Web app móvil primero para que inquilino y casero documenten con fotos el estado de una vivienda a la
entrada y a la salida, y generen un informe en el que las manipulaciones posteriores se detectan.
Proyecto Capstone de Ingeniería Informática (UAX), curso 2026/27, de Jiachen Ye y Pablo Lobato.

## El problema

En el arrendamiento de vivienda en España, la fianza legal es de una mensualidad de renta (art. 36.1
de la Ley 29/1994, de Arrendamientos Urbanos). Al devolverla, sin un registro ordenado del estado
inicial es difícil distinguir un daño de algo que ya estaba o del desgaste por el uso.

> FianzaGuard **no da asesoramiento legal**: genera pruebas ordenadas, fechadas y verificables. No es
> una firma electrónica cualificada ni usa sellado de tiempo de terceros.

## Qué hace

- Recorrido por estancias y elementos con estado, nota y fotos (sin EXIF ni GPS).
- Firma por turnos (inquilino y después casero); cualquier edición anula las firmas.
- Sellado: cadena de eventos con SHA-256, hash raíz, HMAC del servidor y PDF con QR.
- Verificación pública de la inspección, de una foto o de un PDF.
- Comparativa entrada/salida con calculadora orientativa. Interfaz en español e inglés.

## Arranque

Requisitos: Python 3.12 o superior, Node 24 y npm 11. Órdenes para PowerShell desde la raíz del repo.

### Modo demo (sin back end)

Los datos, ficticios, viven solo en el navegador (IndexedDB).

```powershell
cd frontend
npm ci
npm run dev:demo
```

Abre <http://localhost:5173> y pulsa **Ver demo**.

### Modo http (front y back)

Terminal 1, back end:

```powershell
cd backend
py -m venv .venv   # o python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m app.seed
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Terminal 2, front:

```powershell
cd frontend
npm ci
npm run dev
```

- Web: <http://localhost:5173> (redirige `/api` al puerto 8000). OpenAPI: <http://localhost:8000/docs>.
- `app.seed` carga las cuentas `lucia@demo.fianzaguard.test` (inquilina) y
  `andres@demo.fianzaguard.test` (casero), contraseña `Demo-Fianza-2026`. Solo para desarrollo: el
  seed se niega a ejecutarse con `FG_ENV=prod`.
- Base de datos y ficheros quedan en `backend/data/`.

### Docker (PostgreSQL, API y nginx)

Copia `.env.example` a `.env`, rellena los valores y ejecuta:

```powershell
docker compose up --build
```

La web queda en <http://localhost:8088> (solo local; de cara a internet necesita un proxy con HTTPS).
Para pararlo, `docker compose down` (los datos quedan en sus volúmenes).

### Configuración

Variables `FG_*` del back y `VITE_*` del front: ver [`CLAUDE.md`](CLAUDE.md#variables-de-entorno). Con
`FG_ENV=prod` los tres secretos son obligatorios.

## Arquitectura

- `frontend/`: React, TypeScript y Vite. Las páginas usan la interfaz `Api`, con dos implementaciones
  (`HttpApi` y `DemoApi`).
- `backend/`: FastAPI y SQLAlchemy; SQLite en desarrollo, PostgreSQL en producción.
- `shared/`: plantillas, datos demo y vectores de hash comunes a Python y TypeScript.

Diagramas: [componentes](docs/architecture/componentes.md) ·
[secuencias](docs/architecture/secuencias.md) · [estados](docs/architecture/estados.md) ·
[datos](docs/architecture/data-model.md). Contrato: [API](docs/architecture/api.md) ·
[hashing](docs/architecture/hashing.md). Decisiones: [`docs/adr/`](docs/adr/).

Uso de la aplicación: [manual](docs/manual/manual.md). Presentación: [defensa](docs/defensa.md).

## Tests

Back end, desde `backend/`:

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m pytest -q
```

`pytest` mide la cobertura y falla por debajo del 80 %. Rendimiento de subida y PDF:
`.\.venv\Scripts\python.exe perf/measure.py`.

Front, desde `frontend/`:

```powershell
npm run test
npm run typecheck
npm run build
npm run build:demo
```

Extremo a extremo (Playwright), desde `e2e/`, con el puerto 8000 libre:

```powershell
npm ci
npx playwright install chromium
npm test
```

`defensa.spec.ts` recorre el guion de la [defensa](docs/defensa.md) en modo demo. Contra la pila de Docker
ya levantada (comprueba además los triggers de PostgreSQL):
`$env:E2E_BASE_URL = "http://localhost:8088"; npm test`. Las capturas del manual se guardan en
`docs/manual/capturas/`. Atajos: `make <objetivo>` o `./make.ps1 <objetivo>` (`install`, `lint`,
`test`, `build`, `seed`, `dev`, `e2e`, `up`, `down`). `./make.ps1 install` crea `backend/.venv` si falta.

## Limitaciones

La verificación contrasta con la cadena o con el HMAC del sello los datos sellados
([ADR-0010](docs/adr/0010-hmac-cubre-lo-no-encadenado.md)). Aun así:

- Quien tenga `FG_SEAL_KEY`, o pueda alterar la base de datos y volver a cerrar la inspección desde la
  aplicación, puede rehacer el sello ([ADR-0011](docs/adr/0011-limites-del-hmac-y-cierre-comprobado.md)). La
  referencia frente a eso es el PDF que cada parte descargó al sellar.
- No se sellan el nombre visible ni el correo de las cuentas, las miniaturas ni el trazo de la firma.
- No se detecta nada anterior al sellado: fotos preparadas, editadas o antiguas, o daños sin fotografiar.
- Las fechas son las del reloj del servidor, sin tercero de confianza.
- No se verifica la identidad de quien firma ni su correo.
- El modo demo no ofrece seguridad: datos y clave están en el navegador.

Otras: [`docs/limitaciones.md`](docs/limitaciones.md).

## Planificación

[`docs/planificacion.md`](docs/planificacion.md) es una **planificación simulada** en cuatro
iteraciones. El desarrollo real se hizo en un plazo menor; las fechas de los commits son las reales.

## Uso de IA

Este proyecto se ha desarrollado con asistencia intensiva de IA:

- **Herramienta**: Claude Code, de Anthropic, con los modelos Opus y Sonnet, trabajando por fases y con
  agentes por papel (backend, interfaz, seguridad, legal y calidad).
- **En qué partes**: código, tests, documentación, textos legales, revisión de seguridad y consulta del BOE.
- **Trazabilidad**: los commits hechos con IA llevan la línea `Co-Authored-By: Claude`; son todos los del
  historial. Las instrucciones dadas a los agentes están en [`CLAUDE.md`](CLAUDE.md).
- **Comprobación**: los resultados se contrastan con tests automáticos y las decisiones constan en
  [`docs/adr/`](docs/adr/). No ha habido revisión profesional de seguridad ni jurídica.

- **Papel de los autores**: Jiachen Ye lleva producto, requisitos, arquitectura lógica y documentación;
  Pablo Lobato, la parte técnica, la arquitectura física, los tests y la demo. Ellos eligieron la idea, el
  alcance y las prioridades, y responden del resultado.

La guía de la asignatura pide usar agentes de IA y valorar su aportación. Esa valoración está en el paquete
de documentación que se entrega aparte (apartado 8).
