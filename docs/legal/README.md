# Textos legales

El texto vigente (versión 20-12-2026, borrador) se publica en `#/privacidad` y vive en
`frontend/src/i18n/legal.es.ts` y `legal.en.ts`. No se duplica aquí.

## Tecnologías en el navegador
Sin cookies, analítica ni píxeles: `localStorage` (`fg-lang`; `fg-demo-user` en demo),
`sessionStorage` (`fg-token`) e IndexedDB (solo demo). No requiere banner de consentimiento.

## Firma con un motor externo (opcional)
Borrador de privacidad, consentimiento y requisitos previos en [`firma-externa.md`](firma-externa.md). Con la
integración apagada (por defecto) no sale nada y el texto vigente no cambia.

## Pendiente antes de usarlo con datos reales
- Si se publica o se usa con datos de terceros: identificar en la página al responsable, un contacto, el
  proveedor de alojamiento y las transferencias. Hoy dice que no hay servicio público.
- Revisión por un abogado.
- Contrato de encargado del tratamiento con el proveedor de alojamiento.
- Fijar un plazo de conservación (hoy no hay borrado automático) y la rotación de registros.
- En la demo, borrar la cuenta no elimina lo sellado, los borradores compartidos ni las invitaciones
  pendientes. «Reiniciar demo» sí vacía IndexedDB y vuelve a cargar los datos de ejemplo.

## Vigencia de la LAU
Comprobada el 20-12-2026 en el [texto consolidado del BOE](https://www.boe.es/buscar/act.php?id=BOE-A-1994-26003#a36)
(informativo, sin valor jurídico):

- **36.1**: fianza de una mensualidad en vivienda. Es el único apartado que cita la aplicación.
- **36.5 y 36.7**: vigentes desde el 8-10-2026 en la redacción del Real Decreto-ley 29/2026, de 6 de octubre
  ([BOE-A-2026-20823](https://www.boe.es/buscar/act.php?id=BOE-A-2026-20823)), convalidado por Acuerdo publicado
  por Resolución de 12-11-2026 ([BOE-A-2026-23755](https://www.boe.es/buscar/act.php?id=BOE-A-2026-23755)). La
  redacción anterior, del RDL 26/2026, quedó sin efecto al derogarlo el Congreso.
- El **36.7** pide que, al finalizar el contrato, las partes dejen constancia escrita del estado de la vivienda
  en un documento firmado por ambas. Si no lo hay, o no recoge desperfectos, se presume, salvo prueba en
  contrario, que se entregó en estado adecuado. No afirmamos que el informe de FianzaGuard cumpla ese requisito.
