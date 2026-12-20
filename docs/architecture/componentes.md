# Componentes

El front solo conoce la interfaz `Api`; según `VITE_API_MODE` se inyecta `HttpApi` (con back) o
`DemoApi` (todo en el navegador). El dominio criptográfico está implementado dos veces, en Python y en
TypeScript, y ambas deben pasar los vectores de `shared/`.

```mermaid
flowchart LR
  subgraph nav["Navegador"]
    UI["Páginas React"] --> API{{"interfaz Api"}}
    API --> HTTP["HttpApi"]
    API --> DEMO["DemoApi"]
    DEMO --> DOM["Dominio TS<br/>canonical · chain · seal · verify"]
    DEMO --> IDB[("IndexedDB")]
  end
  subgraph back["Back end (FastAPI)"]
    R["Routers /api"] --> S["Servicios<br/>inspecciones · sellado · verificación · PDF"]
    S --> DPY["Dominio Python<br/>canonical · chain · seal · verify"]
    S --> DB[("SQLite (desarrollo)<br/>PostgreSQL (producción)")]
    S --> FS[("Disco<br/>fotos, miniaturas, PDF")]
  end
  HTTP -->|"REST + JWT"| R
  SH["shared/<br/>plantillas · datos demo · vectores de hash"] -.-> DEMO
  SH -.-> DOM
  SH -.-> DPY
  SH -.-> S
```

Contrato REST: [`api.md`](api.md) · Formato y cadena: [`hashing.md`](hashing.md) · Tablas:
[`data-model.md`](data-model.md) · Secuencias: [`secuencias.md`](secuencias.md) · Estados:
[`estados.md`](estados.md)
