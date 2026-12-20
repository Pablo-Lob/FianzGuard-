export const legalEs = {
  link: 'Aviso legal y privacidad',
  title: 'Aviso legal y política de privacidad',
  draft: 'Borrador de un proyecto académico, sin revisión jurídica profesional. Versión de 20 de diciembre de 2026.',
  deposit: 'En el arrendamiento de vivienda, la fianza legal es de una mensualidad de renta (art. 36.1 de la Ley 29/1994, de Arrendamientos Urbanos). Las garantías adicionales son aparte.',
  calcScope: 'Los costes los escribes tú. El resultado es una resta orientativa: no decide qué puede retener el casero ni vincula a las partes.',
  sections: [
    {
      title: 'Quién es responsable',
      items: [
        'FianzaGuard es un trabajo universitario (Capstone de Ingeniería Informática, UAX) sin servicio público: se ejecuta en el equipo de quien lo instala.',
        'Quien lo instale y lo use con datos de otras personas es el responsable del tratamiento. Antes tiene que indicar aquí su identidad y un contacto.',
        'Alojamiento: ninguno. No hay proveedor externo mientras se ejecute en local.',
      ],
    },
    {
      title: 'Aviso legal',
      items: [
        'FianzaGuard es un producto mínimo viable de un trabajo universitario. No es un servicio comercial, no cobra nada y se ofrece sin garantías de disponibilidad ni de conservación de los datos. No lo uses como única copia de tus pruebas.',
        'No presta asesoramiento legal. El sello permite comprobar si un informe ha cambiado desde que se cerró; no demuestra que lo recogido sea cierto, no es una firma electrónica cualificada ni garantiza que se admita como prueba. La firma dibujada es opcional y no acredita la identidad.',
      ],
    },
    {
      title: 'Qué datos se tratan',
      items: [
        'Cuenta: correo, nombre visible y contraseña (se guarda un resumen criptográfico, no la contraseña).',
        'Vivienda: dirección, nombre corto, fecha de inicio del contrato, importe de la fianza y papel de cada parte.',
        'Inspección: estados, notas, comentarios, fotos, fechas y el historial de cambios.',
        'Firma: nombre y apellidos y, si la dibujas, la imagen del trazo.',
        'Técnicos: invitaciones de un solo uso y, en la versión con servidor, registros que pueden incluir tu dirección IP.',
        'Las fotos se vuelven a codificar y la copia guardada no lleva metadatos EXIF ni geolocalización. El fichero original no se conserva; sí su huella SHA-256. Lo que se ve en la foto se guarda tal cual: evita personas, documentos o matrículas.',
      ],
    },
    {
      title: 'Para qué y con qué base',
      items: [
        'Prestarte el servicio que pides (cuenta, inspecciones, firma e informes): ejecución de la relación contigo (art. 6.1.b del RGPD).',
        'Conservar lo sellado para la otra parte y proteger el servicio: interés legítimo en disponer de la prueba y en la seguridad (art. 6.1.f del RGPD).',
        'No hay publicidad, analítica, perfiles ni decisiones automatizadas, y no se venden datos.',
      ],
    },
    {
      title: 'Quién puede verlos',
      items: [
        'La otra parte de la vivienda ve los datos de la vivienda, la inspección y los nombres de los firmantes. Quien tenga un enlace de invitación ve tu nombre visible y el nombre corto de la vivienda.',
        'Cualquiera con el identificador de una inspección puede usar la verificación pública: ve el tipo, el estado, fechas, recuentos y huellas, pero no la dirección, los nombres ni las notas.',
        'En local no interviene ningún proveedor ni hay transferencias fuera del Espacio Económico Europeo. Si se publica en internet, el proveedor de alojamiento será encargado del tratamiento y habrá que identificarlo aquí.',
        'Los PDF que alguien descargue quedan fuera de nuestro control.',
      ],
    },
    {
      title: 'Notas y comentarios: no se pueden borrar',
      items: [
        'Las notas y los comentarios son texto libre que entra en la cadena de auditoría. Una vez sellada la inspección no se pueden modificar ni borrar, ni siquiera al borrar tu cuenta.',
        'No escribas en ellos nombres, teléfonos, documentos de identidad, datos de salud ni ningún otro dato personal, tuyo o de terceros. Antes del sellado, corregir una nota tampoco elimina el texto anterior del historial.',
      ],
    },
    {
      title: 'Conservación y borrado de la cuenta',
      items: [
        'No hay borrado automático por antigüedad: los datos se conservan mientras no borres la cuenta, salvo que se retire el proyecto. Puedes borrarla desde «Mis viviendas».',
        'Al borrarla se eliminan los borradores en los que solo has actuado tú, tu correo, contraseña y nombre visible y, en lo sellado, tu nombre de firmante, tu firma dibujada y el PDF guardado. Los borradores con aportaciones de la otra parte se conservan para ella, sin firmas; tus fotos, notas y comentarios en ellos permanecen. Las invitaciones sin usar se eliminan; las ya usadas se conservan, solo con identificadores internos y fechas.',
        'En lo sellado permanecen las fotos, notas, comentarios, fechas, huellas, un identificador interno y los datos de la vivienda, y la otra parte sigue teniendo acceso. Por eso el resultado es una seudonimización, no un anonimato garantizado.',
      ],
    },
    {
      title: 'Modo demo',
      items: [
        'En la demo no hay servidor de datos: lo que introduces se guarda en tu navegador (IndexedDB) y no se envía. El alojamiento de la web puede registrar tu IP.',
        'Para eliminarlo todo, borra los datos de este sitio en el navegador. Ni «Borrar mi cuenta» ni «Reiniciar demo» garantizan por sí solos un borrado completo.',
      ],
    },
    {
      title: 'Cookies y almacenamiento local',
      items: [
        'No se usan cookies ni rastreadores. Solo almacenamiento del navegador necesario para funcionar: el idioma elegido, la sesión y, en la demo, sus datos.',
      ],
    },
    {
      title: 'Tus derechos',
      items: [
        'Puedes pedir acceso, rectificación, supresión, limitación, portabilidad u oponerte escribiendo a quien sea responsable de la instalación que usas. Parte de lo sellado puede conservarse para la defensa de reclamaciones (art. 17.3.e del RGPD).',
        'Puedes reclamar ante la Agencia Española de Protección de Datos (www.aepd.es).',
      ],
    },
  ],
};
