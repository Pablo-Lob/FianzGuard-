# Limitaciones conocidas

Aceptadas para el MVP académico; habría que resolverlas antes de un uso real.

- El inicio de sesión no limita los intentos (sin protección contra fuerza bruta).
- No se envía `Content-Security-Policy` (ni `Strict-Transport-Security`, que dependen del despliegue).
- El registro responde `EMAIL_TAKEN`, así que revela qué correos tienen cuenta. No se verifica el correo.
- El JWT se guarda en `sessionStorage` y no se puede revocar antes de que caduque (60 min).
- La verificación comprueba las copias completas de las fotos; las miniaturas no están selladas.
- Las notas, comentarios y fotos selladas no se pueden borrar (ADR-0005).
- El sello no es una firma electrónica cualificada ni usa un sello de tiempo de terceros (ADR-0003).
- El front no cierra la sesión solo cuando el token caduca: las peticiones fallan hasta volver a entrar.
