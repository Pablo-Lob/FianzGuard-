# ADR-0010 — El HMAC del sello cubre lo que no entra en la cadena y las tablas se contrastan con los eventos

- Estado: aceptado (2026-12-20). Amplía el ADR-0003.
- Contexto: la verificación respondía «Íntegra» tras cambiar en la base de datos la dirección o la
  fianza, el nombre o la fecha de una firma, los comentarios, `sha256_original` o `pdf_sha256`. Con
  este último, un PDF inventado salía como auténtico.
- Decisión:
  - `root_mac` deja de ser el HMAC de la raíz sola y pasa a cubrir `root`, `pdf_sha256`, `sealed_at`
    y dirección, referencia, fecha de contrato y fianza (hashing.md §5).
  - La verificación contrasta comentarios, firmas (con el compromiso del nombre), datos de las fotos,
    tipo y vivienda de la inspección con los eventos encadenados. Sin nombre solo se admite la firma
    de una cuenta dada de baja.
  - Una foto o un PDF solo se confirman si la cadena, la raíz y el HMAC son válidos.
  - No cambian los eventos, la raíz ni el PDF; no hay columnas ni códigos de error nuevos.
- Consecuencias: los sellos creados antes de este cambio dan `MAC_INVALID` (no había datos reales).
  Los datos de la vivienda quedan comprometidos con la clave del servidor, no en la raíz impresa:
  quien tenga la clave puede rehacer el HMAC, y solo lo delata el PDF entregado.
