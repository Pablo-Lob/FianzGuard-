# Traspaso de FianzaGuard (tras F6)

Los resultados son los que informaron los agentes que hicieron cada parte.

## Dónde está todo

| Qué | Ruta |
|---|---|
| Arranque y arquitectura | `README.md` |
| Reglas del repositorio | `CLAUDE.md` |
| API, hash, modelo y diagramas | `docs/architecture/` |
| Decisiones | `docs/adr/` |
| Guion de demo y preguntas del tribunal | `docs/defensa.md` |
| Manual y capturas | `docs/manual/` |
| Limitaciones conocidas | `docs/limitaciones.md` |
| Textos legales | `docs/legal/` |
| Backend, interfaz, E2E | `backend/`, `frontend/`, `e2e/` |
| Vectores, plantillas y datos demo | `shared/` |
| Docker y comandos | `Dockerfile`, `docker-compose.yml`, `make.ps1`, `Makefile` |

## Estado

F0 a F6 terminadas, salvo los datos que debe aportar el autor. Comprobado el 20-12-2026 en Windows 11 con
Python 3.14, Node 24 y Docker 29:

| Comprobación | Resultado |
|---|---|
| Ruff (reglas y formato) | Sin avisos |
| pytest | 268 tests, cobertura 98,02 % |
| Vitest, typecheck, `build`, `build:demo` | 173 tests; todo correcto |
| E2E | 3 tests en verde en local (SQLite) y contra Docker (PostgreSQL) |
| Guion de la defensa a 360 px | Ensayado en el navegador; los dos PDF, con el E2E |

Tiempos de `backend/perf/measure.py` (dos pasadas, Docker parado; límites: 2 s y 10 s):

| Medida | Pasada 1 | Pasada 2 |
|---|---|---|
| Subida de una foto de unos 5 MB, máximo de 40 | 0,474 s | 0,616 s |
| PDF borrador con 40 fotos | 2,739 s | 2,558 s |
| Cierre: sello y PDF con 40 fotos | 4,215 s | 4,198 s |
| Verificación pública con 40 fotos | 0,396 s | 0,413 s |

No son comparables con los de F4, medidos en otro equipo.

## Revisión de F5

Ningún hallazgo crítico ni alto. Corregido, con tests:

- Medio: se podía volver a cerrar una inspección reescrita en la base de datos; ahora se comprueba antes
  de sellar. Queda un límite, explicado en el ADR-0011.
- Bajos: sello borrado dado por «Sin sellar», fecha y autor de las fotos sin contrastar, fotos ajenas a la
  cadena, errores 500 con datos corruptos, textos que crecían al normalizar, baja sin bloqueo en
  PostgreSQL, ficheros huérfanos e imagen de la API sin `FG_ENV=prod`.
- Interfaz: singular de los recuentos e invitaciones pendientes tras la baja en la demo.

Sin corregir y documentado en `limitaciones.md`: verificación pública sin límite de peticiones y API
conectada como dueña de las tablas.

## Qué falta

1. Rellenar «Uso de IA» en `README.md` y la pregunta 12 de `docs/defensa.md`.
2. Rellenar los datos entre corchetes de la página de privacidad (ES y EN).
3. Cronometrar la exposición en voz alta y probar con fotos de un móvil real.

Sin comprobar: CI en GitHub (no hay remoto), `Makefile` ejecutado de verdad, HTTPS y el bloqueo de la baja
de cuenta con peticiones simultáneas en PostgreSQL.
