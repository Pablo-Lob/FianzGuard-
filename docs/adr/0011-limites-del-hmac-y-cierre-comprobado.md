# ADR-0011 — Límites del HMAC y cierre comprobado

- Estado: aceptado (2026-12-20). Precisa los ADR-0003 y 0010.
- Contexto: la revisión de seguridad confirmó que quien puede escribir en la base de datos y quitar los
  triggers no necesita `FG_SEAL_KEY`: reescribe la cadena, borra el sello, devuelve la inspección a
  `FIRMADA_AMBOS` y pide a la propia aplicación que la cierre. El HMAC resultante es válido.
- Decisión:
  - Antes de sellar se comprueba que la cadena es íntegra, que no tiene ya un `CERRADA` y que cada foto
    guardada coincide con su hash. Si no, 409 y no se sella.
  - La verificación exige un único `CERRADA`, al final, y trata como «Manipulada» una cadena cerrada sin
    sello. También contrasta la fecha y el autor de cada foto, y que toda foto esté en la cadena.
  - Los triggers impiden borrar un sello o cambiar sus datos (sí se puede retirar el PDF en una baja).
  - Los datos corruptos dan «Manipulada», no un error del servidor.
- Consecuencias: esto encarece el ataque, pero no lo impide si también se quita el `CERRADA` antiguo.
  Frente a quien controla la base de datos, la referencia es la raíz impresa en el PDF y el QR que guarda
  cada parte. No cambian el formato `v` = 1 ni los vectores. Las fotos subidas antes de este cambio podían
  tener una fecha unos milisegundos distinta a la de su evento, así que sus sellos pueden salir como
  «Manipulada» (no había datos reales).
