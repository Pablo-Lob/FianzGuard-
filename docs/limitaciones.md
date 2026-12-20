# Limitaciones conocidas

Aceptadas para el MVP académico; habría que resolverlas antes de un uso real.

- El inicio de sesión no limita los intentos (sin protección contra fuerza bruta).
- La `Content-Security-Policy` solo la envía el nginx de Docker para el front (`default-src 'self'`,
  con `style-src 'unsafe-inline'` e imágenes `data:` y `blob:`); el servidor de desarrollo y la demo
  estática no la llevan. No se envía `Strict-Transport-Security`: depende de que haya HTTPS delante.
- El registro responde `EMAIL_TAKEN`, así que revela qué correos tienen cuenta. No se verifica el correo.
- El JWT se guarda en `sessionStorage` y no se puede revocar antes de que caduque (60 min).
- La verificación comprueba las copias completas de las fotos; las miniaturas y el trazo de la firma no
  están sellados, ni el nombre visible ni el correo de las cuentas.
- Los datos de la vivienda van cubiertos por el HMAC del sello, no por la raíz impresa (ADR-0010).
- Quien pueda escribir en la base de datos y quitar los triggers puede rehacer una inspección y volver a
  cerrarla desde la aplicación, sin conocer `FG_SEAL_KEY`. Solo lo delata la raíz impresa en el PDF o el QR
  (ADR-0011). En Docker, la API se conecta a PostgreSQL con el usuario dueño de las tablas.
- La verificación pública no limita las peticiones y relee todas las fotos en cada una.
- No hay copia de seguridad automática de los volúmenes ni límite de almacenamiento por cuenta.
- Las notas, comentarios y fotos selladas no se pueden borrar (ADR-0005).
- El sello no es una firma electrónica cualificada ni usa un sello de tiempo de terceros (ADR-0003).
- El front no cierra la sesión solo cuando el token caduca: las peticiones fallan hasta volver a entrar.
