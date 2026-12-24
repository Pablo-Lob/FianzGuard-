# Limitaciones conocidas

Aceptadas para el MVP académico; habría que resolverlas antes de un uso real.

- El inicio de sesión se bloquea 15 minutos tras 5 fallos por correo (30 por IP), exista o no la cuenta; el registro
  admite 20 por hora y IP y la verificación pública 60 por minuto y IP. Los contadores viven en memoria de un solo
  proceso (se pierden al reiniciar y no se comparten entre réplicas) y, detrás de un proxy, la IP es la del proxy.
  Bloquear por correo permite que un tercero bloquee temporalmente a una persona concreta.
- La `Content-Security-Policy` solo la envía el nginx de Docker para el front (`default-src 'self'`,
  con `style-src 'unsafe-inline'` e imágenes `data:` y `blob:`); el servidor de desarrollo y la demo
  estática no la llevan. No se envía `Strict-Transport-Security`: depende de que haya HTTPS delante.
- El registro responde `EMAIL_TAKEN`, así que revela qué correos tienen cuenta (solo se limita por IP). Cerrarlo exige verificar el correo, que no existe en el MVP. No se verifica el correo.
- El JWT se guarda en `sessionStorage` y no se puede revocar antes de que caduque (60 min).
- La verificación comprueba las copias completas de las fotos; las miniaturas y el trazo de la firma no
  están sellados, ni el nombre visible ni el correo de las cuentas.
- Los datos de la vivienda van cubiertos por el HMAC del sello, no por la raíz impresa (ADR-0010).
- Quien pueda escribir en la base de datos y quitar los triggers puede rehacer una inspección y volver a
  cerrarla desde la aplicación, sin conocer `FG_SEAL_KEY`. Solo lo delata la raíz impresa en el PDF o el QR
  (ADR-0011). En Docker, la API se conecta a PostgreSQL con el usuario dueño de las tablas.
- La verificación pública relee todas las fotos en cada petición: no se cachea para no debilitar la detección de ficheros alterados (ADR-0011).
- No hay copia de seguridad automática de los volúmenes ni límite de almacenamiento por cuenta.
- Las notas, comentarios y fotos selladas no se pueden borrar (ADR-0005).
- El sello no es una firma electrónica cualificada ni usa un sello de tiempo de terceros (ADR-0003).
- El front no cierra la sesión solo cuando el token caduca: las peticiones fallan hasta volver a entrar.
- Firma con motor externo (opcional, ADR-0012): los campos de las respuestas del servicio y sus rutas están sin
  contrastar con uno real; el servicio conserva el PDF y los datos de los firmantes aunque se borre la cuenta;
  la verificación pública no comprueba aún el PDF firmado ni `signed_mac`; no hay revocación de una solicitud pendiente.
  La búsqueda de una solicitud ya creada solo lee una página de resultados: si el servicio indica que la lista está
  paginada, FianzaGuard no crea otra solicitud y deja el envío en `FALLIDA`. Cancelar por baja de cuenta corta el
  seguimiento en FianzaGuard, pero la solicitud sigue viva en el servicio de firma (no hay revocación).
