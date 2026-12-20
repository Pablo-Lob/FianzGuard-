# ADR-0005 — Privacidad, anonimización y texto libre

- Estado: aceptado (2026-12-20)
- Decisión: los eventos no contienen email ni nombres: `actor` es un UUID y el nombre del firmante va
  como compromiso `SHA256(nonce || nombre)`; nombre y nonce en `signer_pii`. Borrar la cuenta elimina
  los borradores en los que solo ha actuado el usuario. Los borradores con aportaciones de la otra parte se
  conservan (son también su prueba): se anulan las firmas y, si no hay nada sellado, el usuario sale de la
  vivienda; sus fotos, notas y comentarios permanecen sin nombre. En lo sellado, borra `signer_pii`, vacía el usuario y elimina el PDF
  guardado (contiene nombres). La cadena y la raíz no cambian: los PDF ya descargados siguen siendo
  verificables por la raíz.
- Riesgo aceptado: notas y comentarios son texto libre dentro de la cadena y no se pueden borrar tras
  sellar. Mitigación: aviso visible junto a cada campo ("No escribas datos personales: el texto queda en
  el informe sellado y no se puede borrar") y mención en la política de privacidad (revisión de `legal`).
- La verificación pública no expone dirección, nombres ni notas.
