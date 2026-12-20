# Estados de una inspección

```mermaid
stateDiagram-v2
  [*] --> BORRADOR: INSPECCION_CREADA
  BORRADOR --> BORRADOR: editar / foto / comentario
  BORRADOR --> FIRMADA_INQUILINO: firma el inquilino
  FIRMADA_INQUILINO --> FIRMADA_AMBOS: firma el casero
  FIRMADA_INQUILINO --> BORRADOR: editar o foto (FIRMAS_REINICIADAS)
  FIRMADA_AMBOS --> BORRADOR: editar o foto (FIRMAS_REINICIADAS)
  FIRMADA_AMBOS --> CERRADA: cerrar y sellar
  CERRADA --> [*]
```

- Los comentarios no anulan las firmas.
- La SALIDA solo se puede crear con la ENTRADA `CERRADA`.
- En `CERRADA` cualquier escritura responde 409 `INSPECTION_SEALED`.
- La baja de cuenta de una parte también puede anular las firmas de un borrador compartido.
