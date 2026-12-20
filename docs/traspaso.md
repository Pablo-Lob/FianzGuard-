# Traspaso de FianzaGuard (tras F4)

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

F0 a F4 terminadas. Backend: 216 tests, cobertura 98 %. Interfaz: 150 tests. E2E en verde en local (SQLite) y contra PostgreSQL con Docker.

## Qué falta

Antes de presentar:

1. Rellenar «Uso de IA» en `README.md` y la pregunta 12 de `docs/defensa.md`.
2. Rellenar los datos entre corchetes de la página de privacidad.
3. Borrar `backend/data/` si existe: los sellos anteriores al último cambio salen como «Manipulada».
4. Ensayar la demo con `docs/defensa.md`.
5. Probar con fotos de un móvil real.

Trabajo pendiente:

- Revisión de seguridad de los últimos cambios (ADR-0010, `verify.py`, `verification.py`, `sealing.py`, Docker).
- Revisión de QA de `e2e/`, `ci.yml` y `DemoApi.ts`.
- Comparativa: «1 empeoran · 1 imputables» no concuerda en singular.
- Enlazar las capturas en `docs/manual/manual.md` y repetir `07-comparativa.png`.
- Volver a ejecutar `backend/perf/measure.py`: los tiempos medidos (subida máx. 0,27 s, PDF de 40 fotos 1,24 s) son anteriores al último cambio.
- Resumen final: arranque, tests, cobertura, tiempos y defectos corregidos.

Sin comprobar: CI en GitHub (no hay remoto), `Makefile` ejecutado de verdad, HTTPS.
