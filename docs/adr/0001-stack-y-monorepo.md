# ADR-0001 — Stack y monorepo

- Estado: aceptado (2026-12-20)
- Contexto: Capstone con stack obligatorio y entrega inminente; dos carriles de trabajo en paralelo.
- Decisión: monorepo con `backend/` (FastAPI, SQLAlchemy 2, SQLite en dev/tests, PostgreSQL en prod),
  `frontend/` (React + TS strict + Vite, HashRouter), `shared/` (plantillas, demo y vectores) y `e2e/`.
  Un único contenedor sirve la API y el front compilado; `docker-compose` añade PostgreSQL.
  TypeScript 5.9 en vez de 7.x para no depender del compilador nuevo.
- Consecuencias: `shared/` es la única fuente común; propiedad de carpetas fijada en `CLAUDE.md`.
