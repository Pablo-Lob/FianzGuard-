# Defensa

Demo de 5 a 7 minutos en modo demo (no necesita back ni red una vez instaladas las dependencias).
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
| 6:00 | Cierre | Qué no detecta (pregunta 4) y trabajo futuro: sellado de tiempo RFC 3161 o firma publicable, y sellar también los datos de la vivienda. |

**Restaurar la demo** borra la salida recién sellada; es lo esperado. Si algo falla, **Reiniciar demo**
y entra de nuevo.

## Preguntas probables

**1. ¿Por qué no usáis blockchain?**
Basta una cadena de hashes más un HMAC y una raíz que las partes guardan fuera del servidor. No hay
consenso entre muchos nodos, así que una blockchain añadiría coste y complejidad. Para anclar la fecha
ante terceros, el siguiente paso sería un sello de tiempo RFC 3161.

**2. ¿Para qué el HMAC si ya hay cadena de hashes?**
Quien controla la base de datos puede recalcular toda la cadena. Sin `FG_SEAL_KEY` no puede generar un
HMAC válido. Con la clave sí, y entonces solo lo delata la raíz impresa en el PDF/QR.

**3. ¿Qué es la serialización canónica y por qué importa?**
El mismo dato debe producir los mismos bytes en Python y en TypeScript: claves ordenadas, sin floats,
texto en NFC. Ambas implementaciones pasan los mismos vectores (`shared/hash-vectors.json`).

**4. ¿Qué ataques NO detecta el sistema?**
- Engaños antes de sellar: foto preparada, editada, antigua o de otro sitio; daño sin fotografiar.
- Cambios en la base de datos fuera de lo sellado: dirección, referencia, fecha de contrato, importe de
  la fianza, nombre y fecha de firma mostrados, tabla de comentarios, `sha256_original` y `pdf_sha256`.
  La verificación sigue diciendo «Íntegra»; con `pdf_sha256` un PDF falso pasaría por auténtico.
- Servidor con la clave que rehace todo: solo se ve comparando con la raíz de un PDF guardado.
- Operador que modifica el código de verificación o el reloj del servidor.
- Suplantación: no se comprueba identidad ni correo, y el login no limita intentos.
- Manipulación de borradores.

**5. ¿Cómo arreglarías el hueco de los datos fuera del sello?**
Incluyendo en el evento `CERRADA` un resumen de los datos de la vivienda y de las firmas, contrastando
las tablas con los eventos y metiendo `pdf_sha256` en el HMAC. Cambiar el formato exige un ADR nuevo,
regenerar los vectores y versionar (`v` = 2).

**6. ¿Tiene validez legal?**
No lo afirmamos. Es un registro ordenado y verificable; la firma no es electrónica cualificada. Su
valor lo apreciaría quien resuelva el conflicto.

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
Vitest en el front. Puedo ejecutarlos: `python -m pytest -q` y `npm run test`.

**12. ¿Cuánto se tardó y usasteis IA?**
La planificación en cuatro iteraciones es simulada; el desarrollo real se hizo en un plazo menor y las
fechas de los commits son las reales. Sí se usó asistencia de IA.
**[PENDIENTE DEL AUTOR: completa con tu uso concreto según la normativa de la asignatura.]**
