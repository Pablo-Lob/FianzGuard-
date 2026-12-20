# Defensa

La presentación dura 10 minutos en total. Esta demo ocupa de 5 a 7 si se hace entera: recórtala para que
quepan planificación, arquitectura, uso de IA, lecciones y futuro.

Demo en modo demo (no necesita back ni red una vez instaladas las dependencias).
Cronométrala al ensayar.

## Antes de entrar

1. `cd frontend; npm ci; npm run dev:demo` y abre <http://localhost:5173>.
2. Pulsa **Reiniciar demo**, idioma en español y vista móvil (F12, ancho 360 px).
3. Prepara el PDF: **Ver demo** → la vivienda → Entrada **Informe** → **Descargar PDF sellado**. En
   PowerShell, crea la copia alterada:

```powershell
cd $env:USERPROFILE\Downloads
Copy-Item entrada.pdf entrada-alterada.pdf
Add-Content entrada-alterada.pdf "x"
```

4. Vuelve a la portada y deja la sesión sin tocar la salida.

## Guion

| Min | Acción | Qué decir |
|---|---|---|
| 0:00 | Portada | La fianza de vivienda es de una mensualidad (art. 36.1 LAU). El problema es probar cómo estaba el piso. No damos asesoramiento legal. |
| 0:45 | **Ver demo** → «Piso compartido en Lavapiés» | Dos partes; entrada sellada y salida en borrador. Datos ficticios. |
| 1:15 | **Comparar entrada y salida**; escribe un coste en la encimera | Tres elementos empeoran: encimera, paredes y sofá. El desgaste normal no suma y los costes los pone el usuario. |
| 2:15 | Vuelve; Salida → **Revisar y firmar**; firma como Lucía | Turnos: primero el inquilino. Editar ahora anularía la firma. No se firma una versión que no se ha visto. |
| 3:00 | **Ver como** Andrés → firma → **Cerrar y sellar** | Cada cambio es un evento encadenado con SHA-256. Al cerrar se calcula la raíz y su HMAC. |
| 3:45 | **Verificar** | «Íntegra»: se recalcula cadena, estado, fotos y sello. La raíz del enlace coincide. No se ven nombres ni dirección. |
| 4:30 | **Simular manipulación** | Cambia un solo byte de una foto: «Manipulada», `PHOTO_HASH`, e indica cuál. |
| 5:00 | **Restaurar la demo**; **Mis viviendas** → la vivienda → Entrada → **Verificar** → **Comprobar un PDF**: `entrada.pdf` y luego `entrada-alterada.pdf` | El original es «auténtico»; la copia queda «Sin confirmar» aunque cite la raíz. |
| 6:00 | Cierre | Qué no detecta (pregunta 4) y trabajo futuro: sellado de tiempo RFC 3161 o firma publicable, para no depender solo de la clave del servidor. |

**Restaurar la demo** borra la salida recién sellada; es lo esperado. Si algo falla, **Reiniciar demo**
y entra de nuevo.

## Preguntas probables

**1. ¿Por qué no usáis blockchain?**
Basta una cadena de hashes más un HMAC y una raíz que las partes guardan fuera del servidor. No hay
consenso entre muchos nodos, así que una blockchain añadiría coste y complejidad. Para anclar la fecha
ante terceros, el siguiente paso sería un sello de tiempo RFC 3161.

**2. ¿Para qué el HMAC si ya hay cadena de hashes?**
Quien edita la base de datos puede recalcular toda la cadena, pero no escribir a mano un HMAC válido sin
`FG_SEAL_KEY`. No es infalible: si además quita los triggers, borra el sello y vuelve a cerrar desde la
aplicación, obtiene uno válido. Entonces solo lo delata la raíz impresa en el PDF/QR que guarda cada
parte (ADR-0011). Lo encontró la revisión de seguridad.

**3. ¿Qué es la serialización canónica y por qué importa?**
El mismo dato debe producir los mismos bytes en Python y en TypeScript: claves ordenadas, sin floats,
texto en NFC. Ambas implementaciones pasan los mismos vectores (`shared/hash-vectors.json`).

**4. ¿Qué ataques NO detecta el sistema?**
- Engaños antes de sellar: foto preparada, editada, antigua o de otro sitio; daño sin fotografiar.
- Operador que rehace la inspección entera, con la clave o volviendo a cerrarla: solo se ve comparando con
  la raíz de un PDF guardado.
- Cambios en lo que no se sella: nombre visible y correo de las cuentas, miniaturas y trazo de firma.
- Operador que modifica el código de verificación o el reloj del servidor.
- Suplantación: no se comprueba identidad ni correo, y el login no limita intentos.
- Manipulación de borradores.

**5. ¿Qué pasa si alguien toca la base de datos fuera de las fotos y las notas?**
Se detecta. El HMAC del sello cubre la raíz, el SHA-256 del PDF, la fecha del sello, la dirección, la
referencia, la fecha de contrato y la fianza; comentarios, firmas y `sha256_original` se contrastan
con los eventos encadenados (ADR-0010). Cambiar `pdf_sha256` para colar un PDF falso da «Manipulada»
y el PDF no se reconoce. Lo encontramos revisando nuestro propio diseño y hay un test por caso.

**6. ¿Tiene validez legal?**
No lo afirmamos. Es un registro ordenado y verificable; la firma no es electrónica cualificada. Su
valor lo apreciaría quien resuelva el conflicto. El problema sí está en la ley: desde el 8-10-2026, el
art. 36.7 LAU pide dejar constancia escrita y firmada del estado de la vivienda al terminar el contrato
(RDL 29/2026, convalidado; comprobado en el BOE el 20-12-2026). No decimos que nuestro informe cumpla por
sí solo ese requisito.

**7. ¿Cómo cumplís el RGPD si la cadena no se puede borrar?**
Los eventos usan un UUID y un compromiso `SHA256(nonce || nombre)`; nombre y nonce están aparte y se
borran en la baja. Las fotos se guardan sin EXIF ni GPS. Riesgo aceptado: notas, comentarios y fotos
selladas permanecen. Los textos legales son un borrador sin revisión de abogado.

**8. ¿Qué pasa si las dos partes editan a la vez?**
Bloqueo optimista: cada escritura de contenido sube `version`; si editas o firmas con una antigua, 409
`VERSION_CONFLICT`.

**9. ¿Cómo aisláis los datos entre usuarios?**
Cada acceso comprueba la pertenencia a la vivienda y responde 404 a quien no es miembro. Las imágenes y
el PDF van con URL firmada que caduca a los 10 minutos. Contraseñas con Argon2id.

**10. ¿La demo es de verdad o una maqueta?**
Ejecuta la misma interfaz y el mismo formato de hash en el navegador con WebCrypto, pero no es segura:
la clave va en el código. El sistema real es el modo `http`.

**11. ¿Cómo lo habéis probado?**
Vectores compartidos, tests de propiedades (Hypothesis), tests de API con cobertura mínima del 80 % y
Vitest en el front. El 20-12-2026: 268 tests de back (98 % de cobertura), 173 de front y 3 E2E con
Playwright, también contra PostgreSQL; uno recorre este guion. Puedo ejecutarlos: `python -m pytest -q` y
`npm run test`.

**12. ¿Cuánto se tardó y usasteis IA?**
La planificación en cuatro iteraciones es simulada; el desarrollo real se hizo en un plazo menor y las
fechas de los commits son las reales. Sí, con uso intensivo: Claude Code, con agentes por papel, en código,
tests, documentación y revisiones. Todos los commits lo indican (`Co-Authored-By: Claude`) y el README lo
declara.
La guía de la asignatura pide usar agentes. Nosotros elegimos la idea, el alcance y las prioridades:
Jiachen en producto, requisitos y arquitectura lógica; Pablo en la parte técnica, los tests y la demo. Cada
uno explica un ejemplo concreto de algo que decidió o corrigió.
