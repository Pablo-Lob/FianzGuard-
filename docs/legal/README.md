# Textos legales

El texto vigente (versión 20-12-2026, borrador) se publica en `#/privacidad` y vive en
`frontend/src/i18n/legal.es.ts` y `legal.en.ts`. No se duplica aquí.

## Tecnologías en el navegador
Sin cookies, analítica ni píxeles: `localStorage` (`fg-lang`; `fg-demo-user` en demo),
`sessionStorage` (`fg-token`) e IndexedDB (solo demo). No requiere banner de consentimiento.

## Pendiente antes de usarlo con datos reales
- Completar los marcadores: responsable, NIF y dirección, correo, alojamiento y transferencias.
- Revisión por un abogado.
- Contrato de encargado del tratamiento con el proveedor de alojamiento.
- Fijar un plazo de conservación (hoy no hay borrado automático) y la rotación de registros.
- La demo no elimina de IndexedDB las fotos de los borradores al borrar la cuenta.
- Verificar la vigencia del art. 36.5 y 36.7 LAU (cambios de 2026, RDL 29/2026); la app solo cita el 36.1.

Fuente de la cita: https://www.boe.es/buscar/act.php?id=BOE-A-1994-26003
