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
- No hay copia de seguridad automática de los volúmenes ni límite de almacenamiento por cuenta.
- Las notas, comentarios y fotos selladas no se pueden borrar (ADR-0005).
- El sello no es una firma electrónica cualificada ni usa un sello de tiempo de terceros (ADR-0003).
- El front no cierra la sesión solo cuando el token caduca: las peticiones fallan hasta volver a entrar.
