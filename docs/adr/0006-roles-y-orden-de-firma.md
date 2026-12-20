# ADR-0006 — Un inquilino y un casero; firma primero el inquilino

- Estado: aceptado (2026-12-20), aprobado por el usuario
- Decisión: una vivienda tiene exactamente un `INQUILINO` y un `CASERO` (UNIQUE(property_id, role)).
  Los estados de la especificación se mantienen literalmente: firma el inquilino y luego el casero; firmar
  fuera de turno es 409. Editar con alguna firma reinicia las firmas.
- Trabajo futuro: N inquilinos (pisos compartidos con contratos individuales) con estado por firmante.
