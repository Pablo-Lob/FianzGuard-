# ADR-0007 — Modo demo sin back end

- Estado: aceptado (2026-12-20)
- Decisión: `VITE_API_MODE=demo` selecciona `DemoApi` (IndexedDB) tras la misma interfaz `Api` que
  `HttpApi`. Se siembra desde `shared/demo-data.json`, que ya trae la cadena calculada: el front la
  verifica con WebCrypto y debe obtener la misma raíz que el back (test cruzado). El PDF de la entrada del
  seed se pregenera con el back; lo creado en demo usa un informe HTML imprimible. Incluye "Simular
  manipulación" para la presentación, solo en demo.
