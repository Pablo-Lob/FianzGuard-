# Firma con un motor externo (SignWhiteHub): borrador legal

Estado: **borrador interno, sin revisión jurídica profesional**. FianzaGuard no da asesoramiento legal.
Alcance: integración **opcional y apagada por defecto**. Con ella apagada, nada sale de FianzaGuard y los
textos vigentes (`frontend/src/i18n/legal.es.ts` y `legal.en.ts`) siguen siendo correctos tal cual.

Los textos publicados viven en `frontend/src/i18n/` (carril B). Este fichero contiene el texto que habría que
trasladar allí cuando se active la integración, más el consentimiento y la lista de requisitos.

## 1. Cambios para la política de privacidad (`legal.es.ts`)

Solo se muestran si la integración está activa en esa instalación. Si está apagada, mantener el texto actual.

### Sección nueva: «Firma con un servicio externo (opcional)»
- Si quien administra la instalación activa la firma con un servicio externo, y tú decides enviar un informe a firma,
  el informe se envía a **SignWhiteHub**, un servicio de firma electrónica que actúa como **encargado del
  tratamiento** por cuenta del responsable de la instalación. Si no lo activas o no pulsas «Enviar a firma»,
  no sale nada.
- **Qué datos viajan:** nombre y correo de cada firmante y el PDF del informe, que incluye la dirección de la
  vivienda, las fotos, notas, comentarios y los nombres que figuren en él.
- **Qué hace el servicio:** envía a cada firmante un correo con un código de verificación, recoge su firma y
  devuelve el PDF firmado con las evidencias del proceso. Qué evidencias exactas genera y cuánto tiempo conserva
  el PDF y los datos de los firmantes: **por confirmar** (ver sección 3).
- **Finalidad y base jurídica:** gestionar la firma que tú solicitas: ejecución de la relación contigo
  (art. 6.1.b del RGPD). Para el firmante que no tiene cuenta en FianzaGuard, el responsable debe poder apoyarse
  en su propio consentimiento o en el interés legítimo de las partes en documentar la entrega de la vivienda
  (art. 6.1.a o 6.1.f); decisión pendiente (ver sección 4).
- **Quién lo ve:** el proveedor de firma, solo para prestar el servicio, y las demás partes del informe. No hay
  publicidad ni perfiles. Ubicación del tratamiento y posibles transferencias fuera del Espacio Económico
  Europeo: **por confirmar**.
- **Conservación:** en FianzaGuard, según la sección «Conservación y borrado de la cuenta». En el proveedor de
  firma, **por confirmar**. Borrar la cuenta en FianzaGuard **no garantiza** hoy el borrado de la copia del
  proveedor (ADR-0005 solo cubre lo local).
- **Derechos:** los mismos que en la sección «Tus derechos»; para ejercerlos sobre la copia del proveedor,
  escribe al responsable de la instalación, que los canalizará al proveedor.

### Ajustes en secciones existentes
- «Quién es responsable»: sustituir «Alojamiento: ninguno» por la lista de proveedores reales (alojamiento y,
  si está activa, firma). La política puede nombrar proveedores; no debe incluir IP, región, ARN, claves ni
  detalles de infraestructura.
- «Qué datos se tratan», línea de firma: añadir «Si usas la firma externa: correo de cada firmante y su
  verificación por código».
- «Quién puede verlos»: la frase «En local no interviene ningún proveedor» solo es cierta con la integración
  apagada; condicionarla.
- «Notas y comentarios»: reforzar que, con la firma externa, ese texto sale también en el PDF enviado.

## 2. Borrador del consentimiento explícito (pantalla previa a «Enviar a firma»)

Casilla sin marcar por defecto; el botón «Enviar a firma» no se activa hasta marcarla. Guardar la versión del
texto y la fecha de aceptación.

> **Enviar el informe a firma electrónica**
>
> Para firmar con un servicio externo, vamos a enviar a **SignWhiteHub** (proveedor de firma electrónica):
> - el **nombre y el correo** de cada firmante, y
> - el **PDF del informe**, que incluye la **dirección de la vivienda, las fotos, las notas y los nombres**
>   que aparecen en él.
>
> Cada firmante recibirá un correo con un código de verificación. Cuando todos hayan firmado, recibiremos el PDF
> firmado con las evidencias del proceso.
>
> Esta firma **no es una firma electrónica cualificada** y FianzaGuard no da asesoramiento legal. Lo enviado
> **no se puede retirar del proveedor desde aquí**; consulta cuánto tiempo lo conserva en la política de
> privacidad. Si no aceptas, puedes seguir usando la firma de FianzaGuard (nombre, casilla y trazo), que no
> envía nada fuera.
>
> [ ] He leído esta información y **consiento** el envío de estos datos a SignWhiteHub.
> [ ] Confirmo que he informado a los demás firmantes de que sus datos se enviarán para firmar. *(solo si
> introduces tú el correo de otra persona)*
>
> [Enviar a firma] [Cancelar] · [Política de privacidad]

Nota de redacción: el texto de «Esta firma no es cualificada» debe confirmarse con el tipo de firma real que
ofrezca SignWhiteHub (**por confirmar**) antes de publicarlo.

## 3. Antes de un uso real (todo «por confirmar» salvo indicación)

1. **Contrato de encargado del tratamiento** con SignWhiteHub (art. 28 del RGPD): objeto, datos, instrucciones,
   confidencialidad, subencargados, medidas de seguridad, asistencia en derechos, borrado o devolución al
   terminar. Hoy no consta. Además, el responsable (quien instale FianzaGuard) y el proveedor deben quedar
   identificados; si fueran la misma persona, documentarlo igualmente.
2. **Retención en SignWhiteHub, sin documentar:** cuánto tiempo guarda el PDF original, el PDF firmado, el
   nombre y correo de los firmantes y los registros del proceso (incluidas posibles IP o datos de dispositivo
   como evidencia). Fijar un plazo y un procedimiento de borrado a petición.
3. **Supresión coordinada:** hoy «Borrar mi cuenta» elimina el PDF local pero no lo que haya en el proveedor.
   Definir si FianzaGuard pedirá el borrado por API y qué pasa con los PDF firmados (la propia evidencia de
   firma puede justificar su conservación; art. 17.3.e del RGPD).
4. **Transferencias:** confirmar dónde se aloja y trata SignWhiteHub y sus subencargados (correo transaccional,
   proveedor de nube). Si hay transferencia fuera del EEE, base del capítulo V del RGPD. Nombrar a los
   proveedores en la política, sin detalles de infraestructura.
5. **Base jurídica del firmante externo:** el firmante que no es usuario de FianzaGuard no ha leído nuestra
   política. Hace falta información previa al primer contacto (art. 13/14 del RGPD), por ejemplo un enlace en el
   correo de firma, y decidir si el consentimiento del usuario que envía basta (no basta por sí solo para datos
   de terceros).
6. **Minimización:** el PDF lleva fotos y notas de texto libre. Valorar si se envía todo o solo lo necesario, y
   mantener el aviso de no escribir datos personales (ADR-0005).
7. **Tipo y valor de la firma:** confirmar qué nivel de firma electrónica ofrece SignWhiteHub y no afirmar más
   en los textos; el sello propio de FianzaGuard sigue sin ser firma cualificada (ADR-0003). La LAU 36.7 exige un
   documento firmado por ambas partes; no afirmamos que esta vía lo cumpla.
8. **Registro de actividades y evaluación:** anotar el tratamiento en el registro de actividades y decidir si
   hace falta una evaluación de impacto (probablemente no con este volumen, pero documentar la razón).
9. **Responsable e información de contacto:** hoy la política dice que no hay servicio público; con terceros
   reales hay que identificar responsable y contacto (ya pendiente en `README.md`).
10. **Brechas:** quién avisa a quién y en qué plazo si SignWhiteHub sufre una brecha (el encargado debe notificar
    al responsable sin dilación; el responsable, a la AEPD en 72 horas cuando proceda, art. 33).
11. **Correo y código de verificación:** confirmar que el código caduca y que el correo no incluye datos del
    informe.
12. Revisión interna final de estos textos antes de activar la integración con usuarios reales; sin abogado
    por ahora, pero no se publican como definitivos sin tu visto bueno.

## 4. Decisiones que quedan para el usuario
- Base jurídica principal de la firma: ejecución de la relación (6.1.b) con el consentimiento como control
  adicional, o consentimiento (6.1.a) como base. Se propone lo primero para el usuario con cuenta y que quien
  envía confirme haber informado al otro firmante.
- Quién es el responsable de la instalación y el contacto que figurará en la política.
- Si se pide a SignWhiteHub la lista de subencargados, la retención y el borrado por API antes de activar.
- Si la integración se activa por instalación (variable) o por usuario; este borrador asume por instalación y
  consentimiento en cada envío.

## Traspaso pendiente
Para `@frontend-backend-senior` (carril B), cuando se implemente la integración:
- Pantalla de consentimiento de la sección 2 (casilla sin marcar, botón desactivado hasta marcarla, versión y
  fecha del texto guardadas en el backend).
- Sección nueva y ajustes de la sección 1 en `legal.es.ts` y `legal.en.ts`, visibles solo con la integración
  activa; actualizar la versión y fecha del borrador.
- Mantener visible el aviso de no escribir datos personales en notas y comentarios.
