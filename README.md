# FianzaGuard

Web app móvil primero para que inquilino y casero documenten con fotos el estado de una vivienda a la
entrada y a la salida, y generen un informe en el que las manipulaciones posteriores se detectan.
Proyecto Capstone de Ingeniería Informática (UAX).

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
python -m venv .venv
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

## Limitaciones

La verificación **no** cubre todo lo que se muestra en pantalla. Quien pueda escribir en la base de
datos del servidor puede cambiar, sin que el resultado deje de ser «Íntegra»:

- dirección, referencia, fecha de contrato e importe de la fianza;
- el nombre y la fecha de firma mostrados, y la tabla de comentarios (la cadena conserva el original,
  pero no se contrasta);
- `sha256_original` de una foto, con lo que otra imagen pasaría como original;
- `pdf_sha256` del sello, con lo que un PDF falso se daría por auténtico.

La referencia frente a esto es el PDF que cada parte descargó al sellar. Además:

- No se detecta nada anterior al sellado: fotos preparadas, editadas o antiguas, o daños sin fotografiar.
- Las fechas son las del reloj del servidor, sin tercero de confianza.
- No se verifica la identidad de quien firma ni su correo.
- El modo demo no ofrece seguridad: datos y clave están en el navegador.

Otras: [`docs/limitaciones.md`](docs/limitaciones.md).

## Planificación

[`docs/planificacion.md`](docs/planificacion.md) es una **planificación simulada** en cuatro
iteraciones. El desarrollo real se hizo en un plazo menor; las fechas de los commits son las reales.

## Uso de IA

Este proyecto se ha desarrollado con asistencia de IA (Claude Code, de Anthropic) en código, tests y
documentación.

> **[PENDIENTE DEL AUTOR]** Ajusta este apartado a la normativa de la asignatura: herramientas usadas,
> en qué partes, qué has revisado o decidido tú y cómo lo declaras.
