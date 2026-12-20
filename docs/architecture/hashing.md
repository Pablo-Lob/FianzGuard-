# Formato canónico v1 y cadena de auditoría

Implementación de referencia: `shared/tools/fg_reference.py`. Vectores: `shared/hash-vectors.json`
(se regeneran con `python shared/tools/gen_shared.py`; nunca se editan a mano). Backend y frontend
implementan su propia versión y **deben** pasar todos los vectores.

## 1. Serialización canónica
- JSON en UTF-8 sin BOM, sin espacios; separadores `,` y `:`.
- Claves de objeto ordenadas recursivamente. Solo se admiten claves `^[a-z][a-z0-9_]*$`.
- Valores: objeto, lista (conserva su orden), cadena, entero, `true`/`false`, `null`.
  - **Sin floats.** Enteros con |n| ≤ 2^53−1 (`Number.isSafeInteger` en TS). Dinero en céntimos.
  - Cadenas: deben estar ya en NFC; prohibidos U+0000–U+001F salvo `\n`, U+007F y surrogates sueltos.
    Escapado estándar de JSON (`\"`, `\\`, `\n`); el resto de Unicode va literal (incluidos U+2028/9).
- Python: `json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False)` tras validar.
  TS: `canonicalize()` recursivo con `Object.keys().sort()` y `JSON.stringify` en las hojas.
- Entrada de usuario: `normalize_text()` aplica NFC y rechaza lo prohibido **antes** de guardar
  (validador de Pydantic en el back, mismo helper en el front).
- Marcas de tiempo: `YYYY-MM-DDTHH:MM:SS.mmmZ` en UTC, truncadas a milisegundos en el servidor
  (es exactamente `Date.prototype.toISOString()`). Fechas sin hora: `YYYY-MM-DD`.
- Hashes: hexadecimal en minúsculas, 64 caracteres.
- Claves, marcas de tiempo, hashes y nonces se validan contra la cadena **completa** (`fullmatch`; sin salto
  de línea final) y solo con dígitos ASCII (`[0-9]`).

## 2. Evento
Cuerpo canónico (todas las claves siempre presentes):
```json
{"v":1,"inspection_id":"<uuid>","seq":1,"type":"<TIPO>","actor":"<uuid usuario>","at":"<ts>","data":{...}}
```
`actor` es el UUID del usuario (seudónimo, nunca email ni nombre).

```
genesis = SHA256( utf8("fianzaguard:genesis:v1:" + inspection_id) )
H_n     = SHA256( utf8("fianzaguard:event:v1\n") || ascii(prev_hex) || "\n" || canonical_bytes(body_n) )
prev_hex = H_{n-1}  (genesis para n = 1)
```
`prev_hex` tiene longitud fija (64), así que la concatenación no es ambigua.

| `type` | `data` |
|---|---|
| `INSPECCION_CREADA` | `property_id, kind (ENTRADA/SALIDA), based_on (uuid/null), template_key, rooms:[{room_id, template_key, name, position, elements:[{element_id, name, position}]}]` |
| `ELEMENTO_ACTUALIZADO` | `element_id, status (BUENO/DESGASTE_NORMAL/DANADO/FALTA), note (≤1000, "" si vacía)` |
| `FOTO_ANADIDA` | `photo_id, element_id, sha256_original, sha256_stored, width, height, size_bytes, mime` |
| `FOTO_RETIRADA` | `photo_id` |
| `COMENTARIO_ANADIDO` | `comment_id, element_id (uuid/null), text (≤1000)` |
| `FIRMADA` | `role (INQUILINO/CASERO), name_commit, accepted (true), drawn_sha256 (hex/null)` |
| `FIRMAS_REINICIADAS` | `reason ("EDICION")` |
| `CERRADA` | `state_digest, photo_count` |

## 3. Compromiso del nombre del firmante (anonimizable)
`name_commit = SHA256( bytes(nonce de 16 bytes) || utf8(NFC(nombre)) )`. Nombre y nonce viven en
`signer_pii`, fuera de la cadena. Al anonimizar se borran: la cadena no cambia y el compromiso deja de
poder abrirse.

## 4. Resumen de estado (detecta edición directa de las tablas)
```
state_digest = SHA256( utf8("fianzaguard:state:v1\n") || canonical({
  "v":1, "inspection_id":..., "rooms":[ {room_id, name, position, elements:[
     {element_id, name, position, status, note, photo_ids:[ordenados, solo no retiradas]} ]} ] }) )
```
Estancias y elementos ordenados por `position`. Se calcula al cerrar (va en el evento `CERRADA`) y la
verificación lo recalcula desde las tablas.

## 5. Hash raíz y sello
```
root = SHA256( utf8("fianzaguard:root:v1\n") || canonical({
  "v":1, "inspection_id":..., "event_count":N, "last_event_hash":H_N,
  "photos":[[photo_id, sha256_stored], ...]   # ordenado por photo_id, solo no retiradas
}) )
root_mac = HMAC-SHA256( key = utf8(FG_SEAL_KEY),
  msg = utf8("fianzaguard:seal:v1\n") || canonical({
    "v":1, "root":root, "pdf_sha256":..., "sealed_at":...,
    "property":{"address":..., "reference":..., "contract_start":..., "deposit_cents":...} }) )   # hex
```
El HMAC cubre lo que no está en la cadena: el PDF sellado, la fecha del sello y los datos de la
vivienda (ADR-0010). En la demo `pdf_sha256` va vacío.
El último evento es siempre `CERRADA`. El QR del PDF apunta a `#/verify/<inspection_id>?r=<root>`.

## 6. Verificación
1. `seq` contiguos desde 1, `prev_hash` encadenado desde genesis, `at` no decreciente, cada `H_n` recalculado.
2. Un único `CERRADA`, el último. `state_digest` recalculado desde tablas = el de ese evento.
3. SHA-256 de cada foto en disco = `sha256_stored`; nº de fotos = `photo_count`.
4. `root` recalculado = `seals.root_hash`; `root_mac` válido; si viene `?r=`, igual a `root`.
5. Las tablas que se muestran coinciden con los eventos (si no, `STATE_DIGEST`): tipo y vivienda de la
   inspección; `sha256_original`, dimensiones, tamaño, tipo, fecha y autor de cada foto, que debe estar en la
   cadena; comentarios; firmas vigentes
   (papel, usuario, fecha y `name_commit` abierto con nombre y nonce). Sin nombre solo vale si la
   cuenta se dio de baja.

| Ataque | Lo detecta |
|---|---|
| Editar un byte de un evento, foto o estado | 1, 3 o 2 |
| Truncar la cadena | `event_count`/`root` del sello; si se reescribe el sello, el HMAC |
| Reescribir cadena + sello solo con acceso a BD | HMAC, si se escribe el sello a mano |
| Reescribir la cadena, borrar el sello y volver a cerrar desde la aplicación (ADR-0011) | Solo el `root` impreso en el PDF/QR |
| Borrar el sello y volver a borrador | Cadena con `CERRADA` sin sello: `CHAIN_BROKEN` |
| Cambiar vivienda, `pdf_sha256` o fecha del sello | HMAC |
| Insertar o editar comentarios, firmas o `sha256_original` | 5 |
| Reescribir todo con la clave | El `root` impreso en el PDF/QR que guardan las partes |
| Manipular un borrador | No se detecta: un borrador no es prueba (se marca con marca de agua) |

## 7. Fotos
Se guarda solo la copia saneada (orientación aplicada, sin EXIF ni GPS). `sha256_original` es el del
fichero recibido (para verificar el original del móvil del usuario); `sha256_stored`, el del fichero
guardado. En el seed demo ambos coinciden porque las PNG no llevan metadatos y se guardan tal cual.
