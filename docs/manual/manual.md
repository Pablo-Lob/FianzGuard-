# Manual de usuario

FianzaGuard ordena, fecha y permite verificar pruebas; no da asesoramiento legal. La interfaz está en
español e inglés (botón **EN** / **ES**) y está pensada para el móvil.

## 1. Entrar

- **Crear cuenta**: correo, nombre visible y contraseña de 10 caracteres como mínimo.
- **Modo demo**: pulsa **Ver demo** en la portada. En la barra superior, **Ver como** cambia entre
  Lucía (inquilina) y Andrés (casero), y **Reiniciar demo** recupera los datos iniciales.

<img src="capturas/01-portada.png" alt="Portada con los botones Ver demo y Crear cuenta" width="240">

## 2. Crear la vivienda e invitar

1. En **Mis viviendas**, abre **Añadir vivienda**: nombre corto, dirección, inicio del contrato, fianza
   en euros y tu papel.
2. Dentro de la vivienda, pulsa **Invitar a la otra parte** y envía el enlace. Vale 7 días y un solo uso.
3. La otra persona lo abre, entra o crea su cuenta y pulsa **Aceptar invitación**.

En modo demo el enlace solo funciona en el mismo navegador.

## 3. Recorrido de entrada

1. Elige plantilla y pulsa **Empezar la entrada**.
2. En cada elemento, marca **Bueno**, **Desgaste normal**, **Dañado** o **Falta**.
3. Añade fotos con **Hacer o elegir foto** (JPEG, PNG o WebP, 10 MB como máximo).
   Debajo de cada una verás su huella SHA-256 y la hora a la que se registró.
4. La nota es opcional: escríbela y pulsa **Guardar nota** (antes hay que marcar un estado).

No escribas datos personales en notas ni comentarios: quedan en el informe sellado y no se pueden
borrar.

<img src="capturas/02-recorrido.png" alt="Recorrido de entrada: estado, nota y foto de un elemento" width="240">

## 4. Revisar, firmar y sellar

1. **Revisar y firmar** muestra las incidencias y permite añadir comentarios, sobre toda la
   inspección o sobre un elemento concreto si no estás de acuerdo; también salen en el informe. Revisa el aviso de
   elementos pendientes: la aplicación no obliga a completarlos todos.
2. Firma primero el inquilino (nombre, casilla de conformidad y, si quieres, firma dibujada) y después
   el casero.
3. Si alguien cambia un estado, una nota o una foto, las firmas se anulan y hay que firmar otra vez.
4. Cualquiera de las partes pulsa **Cerrar y sellar**. Desde entonces no se puede modificar nada.

<img src="capturas/03-firma.png" alt="Revisión y firma del inquilino" width="240">
<img src="capturas/04-sellada.png" alt="Inspección sellada con las dos firmas" width="240">

## 5. Informe y verificación

- **Informe**: versión imprimible y, cuando está disponible, **Descargar PDF sellado** (antes de
  sellar, el PDF lleva la marca BORRADOR). En modo demo, solo la entrada de ejemplo tiene PDF; el resto
  usa **Imprimir o guardar en PDF**.
- **Descarga el PDF al sellar y guárdalo.** Es tu copia independiente del servidor.
- **Verificar** (también sin cuenta, desde el QR o con el identificador):

| Resultado | Significado |
|---|---|
| Íntegra | La cadena, las fotos y el sello coinciden |
| Manipulada | Algo cubierto por el sello ha cambiado; se indica qué |
| Sin sellar | Un borrador todavía no es una prueba |

Al comprobar un PDF, solo «Documento auténtico» indica que es el fichero sellado. «Sin confirmar»
significa que cita la raíz del sello, algo que cualquiera puede copiar en otro PDF. «Íntegra» no cubre
todos los datos en pantalla (ver [limitaciones](../../README.md#limitaciones)).

<img src="capturas/05-informe.png" alt="Informe con el botón Descargar PDF sellado" width="240">
<img src="capturas/06-verificacion.png" alt="Verificación íntegra y PDF auténtico" width="240">
<img src="capturas/08-manipulada.png" alt="Verificación que detecta una foto alterada" width="240">

## 6. Salida y comparativa

1. Con la entrada sellada, pulsa **Empezar la salida**: copia estancias y elementos.
2. Recorre, firmad y sellad igual que en la entrada.
3. **Comparar entrada y salida** muestra lo que empeora, lado a lado. En la calculadora orientativa
   escribes tú los costes; el desgaste normal no suma.

<img src="capturas/07-comparativa.png" alt="Comparativa de entrada y salida con la calculadora orientativa" width="240">

## 7. Historial y baja

- **Historial**: cada cambio, con su hash y el anterior.
- **Borrar mi cuenta** (en Mis viviendas): borra los borradores que solo has tocado tú, conserva sin
  firmas los compartidos y elimina tu correo, contraseña y nombre visible. De lo sellado quita tu
  nombre de firmante, tu firma dibujada y el PDF guardado; las notas, comentarios y fotos selladas se
  conservan. No se puede deshacer.

## 8. Simular una manipulación (solo en modo demo)

En la verificación de una inspección sellada, **Simular manipulación** cambia un byte de una foto y el
resultado pasa a «Manipulada». **Restaurar la demo** recupera los datos iniciales.

<img src="capturas/09-demo-manipulada.png" alt="Demo: manipulación simulada y detectada" width="240">
