# ADR-0012 — Firma del informe con un motor de firma externo (opcional)

- Estado: propuesto (2026-12-24), pendiente de revisión del usuario.
- Contexto: la firma actual (nombre, casilla y trazo) y el sello HMAC no son una firma electrónica cualificada
  ni llevan sello de tiempo de terceros (ADR-0003). Se quiere poder firmar el informe con un servicio externo
  por API, sin tocar la cadena, la raíz ni el sello.
- Decisión:
  - La integración es **opcional y está apagada** (`FG_SWH_ENABLED=false`). Apagada, el comportamiento, las
    rutas y los datos son los de siempre y nada sale de FianzaGuard.
  - **Se firma el PDF del informe ya sellado** (el que lleva impresa la raíz y el QR). La firma externa es un
    añadido posterior al cierre: no entra en la cadena de eventos y no altera `seals` (inmutable, ADR-0010).
  - El cierre no cambia: sigue exigiendo `FIRMADA_AMBOS`. La firma externa se añade después, sobre el informe
    sellado, y los estados de la inspección no cambian.
  - Cuando todos han firmado, el PDF firmado se guarda aparte y su hash queda ligado al sello con un segundo
    HMAC, `signed_mac` (`domain/seal.py`, prefijo `fianzaguard:signed:v1`), que cubre la raíz, el hash del PDF
    sellado, el hash del PDF firmado y el identificador de la solicitud. No cambia el formato canónico ni `v` = 1.
  - Orden secuencial (inquilino y luego propietario) y verificación por correo.
  - El estado de la firma vive en `signature_requests`: `ENVIANDO`, `PENDIENTE_FIRMA`, `FIRMADA`, `FALLIDA`,
    `RECHAZADA`, `EXPIRADA`, `CANCELADA` (baja de una parte; no se reenvía). Se puede volver a enviar desde `ENVIANDO`, `FALLIDA`, `RECHAZADA` y `EXPIRADA`.
  - **Idempotencia propia**: `ENVIANDO` se guarda antes de llamar al servicio; antes de reintentar se busca
    la solicitud por su referencia y solo se crea si no existe.
  - **Consentimiento**: no se envía nada sin la versión vigente del texto aceptada (`FG_SWH_CONSENT_VERSION`) y la
    confirmación de haber informado a los demás firmantes. Se guardan versión y fecha.
  - **Aviso entrante** firmado con HMAC-SHA256 (comparación en tiempo constante). Solo dispara una consulta: el
    estado se toma del servicio, así que un aviso repetido o falsificado con el secreto no cambia nada por sí solo.
    Además, `GET .../external-signature` consulta mientras está pendiente.
  - El cliente HTTP queda tras una interfaz (`SigningProvider`), con un doble en memoria para tests y demo.
    Rutas, cabecera de autenticación y esquema son configuración; la clave y el secreto no se registran.
  - Antes de enviar se comprueba el tamaño del PDF (`FG_SWH_MAX_PDF_MB`, 10 por defecto). Medido: 3,54 MB con
    40 fotos de unos 5 MB.
  - **Límites**: no se consulta al motor si se consultó hace menos de `FG_SWH_MIN_POLL_SECONDS` (15; el aviso firmado
    sí consulta), 10 envíos por hora y usuario, 5 envíos por informe y un `ENVIANDO` reciente bloquea otro envío
    durante `FG_SWH_SENDING_STALE_MINUTES` (5). Las respuestas del motor tienen tope de tamaño (1 MB de JSON,
    `FG_SWH_MAX_SIGNED_PDF_MB` de PDF) y de tiempo total, sin compresión.
  - **Comprobaciones**: antes de `FIRMADA` el PDF firmado debe contener la raíz sellada; el identificador del motor se
    valida; la base y las rutas configuradas se validan (https salvo localhost, sin credenciales ni `//`).
  - **Consentimientos**: cada envío añade una fila a `signature_consents`, de solo inserción (triggers).
  - La baja de cuenta pasa las solicitudes no firmadas a `CANCELADA` y borra el PDF firmado; si el PDF llega después, no se guarda.
- Consecuencias:
  - Datos personales (nombre y correo de los firmantes y el PDF) salen a un tercero solo con consentimiento
    (`docs/legal/firma-externa.md`). Borrar la cuenta elimina el PDF firmado local, no el del proveedor.
  - La baja de cuenta anonimiza también el PDF firmado guardado.
  - Los nombres de campos de las respuestas del servicio son una suposición hasta probar con uno real.
- Trabajo futuro: revocar una solicitud pendiente, borrado por API, token propio en lugar de clave de API.
