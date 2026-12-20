# Planificación simulada (4 iteraciones semanales)

> **Aviso:** esta es una planificación **simulada** con fines académicos: muestra cómo se repartiría el
> trabajo en cuatro iteraciones de una semana. El desarrollo real se hizo en un plazo menor y las fechas
> de los commits del repositorio son las reales; no se han modificado.

| Iteración | Objetivo | Entregables | Criterio de salida |
|---|---|---|---|
| Semana 1 — Fundamentos | Dominio y contrato | Formato canónico v1, cadena de eventos, hash raíz, vectores compartidos, ADR, contrato de API | Tests unitarios y de propiedades en verde en Python y TypeScript con los mismos vectores |
| Semana 2 — API | Flujo de entrada completo | Auth JWT, viviendas, invitación de un uso, recorrido, fotos saneadas, firmas, cierre y sello, aislamiento | Tests de API en verde, cobertura ≥ 80 %, revisión de seguridad sin hallazgos altos |
| Semana 3 — Informe y UI | Pruebas utilizables | PDF con QR, verificación pública, salida y comparativa, pantallas móviles, modo demo | PDF de 40 fotos < 10 s; Vitest en verde; usable a 360 px |
| Semana 4 — Calidad y entrega | Demostrable y desplegable | E2E con manipulación detectada, accesibilidad AA básica, Docker, CI, manual con capturas, revisión legal de textos | E2E estable, `docker compose up` funcional, documentación completa |

## Retrospectiva (se completa al cierre con datos reales)
- Qué fue bien: los vectores de hash compartidos mantienen iguales Python y TypeScript; 269 tests de back,
  175 de front y 3 E2E en verde.
- Qué se recortó y por qué: almacenamiento S3, correo, sellado de tiempo y despliegue público, para
  centrarse en el flujo completo de entrada, firma, sello, verificación y salida.
- Defectos encontrados y corregidos: los de la revisión de F5, en [`traspaso.md`](traspaso.md).
