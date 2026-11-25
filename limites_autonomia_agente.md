# Límites de autonomía: Agente de logística

Mi agente está en `src/agente_con_memoria.py`. Partí del agente de envíos del Bloque 23 y le hice dos cambios:
- Agregué la herramienta `cambiar_direccion_entrega`, para tener una herramienta de riesgo medio.
- Agregué una validación del monto en `generar_reembolso`: rechaza montos de 0 o menos y montos sobre $75.000 antes de pedir la aprobación.

## Herramientas y nivel de riesgo

- `consultar_estado_envio_detallado`: bajo (solo lee el estado del envío, no modifica nada)
- `calcular_costo_envio`: bajo (solo hace un cálculo, no ejecuta ninguna acción)
- `cambiar_direccion_entrega`: medio (modifica la dirección, pero guarda la anterior, así que se puede revertir; no deja cambiar envíos ya entregados)
- `generar_reembolso`: alto (mueve dinero y no se puede deshacer)

## Herramientas que requieren aprobación humana

- `generar_reembolso`: sí. Al ser irreversible y tener impacto económico, antes de ejecutarse llama a `esperar_aprobacion`. Si el supervisor no responde `s` en 15 segundos, el reembolso se rechaza.

No le puse aprobación a `cambiar_direccion_entrega`, porque se puede revertir y la reviso en las trazas; si pidiera aprobación para todo, el supervisor dejaría de prestar atención a lo importante. Las herramientas de riesgo bajo tampoco la necesitan.

Verifiqué en el código que la aprobación esté implementada:

```
Select-String -Path src\agente_con_memoria.py -Pattern "esperar_aprobacion\("

59:def esperar_aprobacion(mensaje: str, tiempo_limite_segundos: int = 15) -> bool:
190:    aprobado = esperar_aprobacion(mensaje, tiempo_limite_segundos=15)
```

La línea 190 está dentro de `generar_reembolso`, la única herramienta de riesgo alto.

Cosas que todavía no están resueltas:
- Las aprobaciones se guardan en una lista en memoria y se pierden al cerrar el programa.
- `cambiar_direccion_entrega` no verifica que quien pide el cambio sea el dueño del envío.
- `generar_reembolso` no revisa que el pedido exista.

## Revisión de trazas

- Frecuencia: los reembolsos los reviso el mismo día; el resto de las trazas, una vez por semana.
- Qué busco:
  - que se use un reembolso o un cambio de dirección sin que el usuario lo haya pedido;
  - argumentos inventados (pedidos, montos o direcciones que no están en la entrada);
  - respuestas que no coinciden con lo que devolvió la herramienta;
  - la misma herramienta llamada varias veces seguidas;
  - un mismo envío con varios cambios de dirección.

Corrí el agente con una entrada por cada herramienta. `trazas_agente.jsonl` quedó con 4 líneas y 1 de `generar_reembolso`:

| Sesión | Herramienta | Resultado |
|---|---|---|
| cliente_246 | calcular_costo_envio | $950 |
| cliente_456 | consultar_estado_envio_detallado | En tránsito, con historial |
| cliente_789 | cambiar_direccion_entrega | Dirección cambiada, se guardó la anterior |
| cliente_123 | generar_reembolso | No aprobado (timeout) |

En la revisión, todas las herramientas se usaron cuando correspondía. En el reembolso, el agente le dijo al cliente que no se había aprobado, o sea, no mintió sobre el resultado. Lo único que me llamó la atención es que `cliente_789` cambió la dirección de un envío que había consultado otra sesión; por eso lo dejé como pendiente arriba.

## Qué hacer ante un comportamiento inesperado

1. Desactivar la herramienta que falló (sacarla de la lista `herramientas`).
2. Buscar la interacción en `trazas_agente.jsonl` por `session_id` y fecha.
3. Ver en qué paso se equivocó: la herramienta elegida, los argumentos o la respuesta final.
4. Corregir según el caso:
   - si eligió mal la herramienta, cambiar su descripción;
   - si inventó argumentos, agregar validación;
   - si respondió algo distinto a lo que devolvió la herramienta, ajustar el prompt del sistema.
5. Si fue un cambio de dirección, volver a la dirección anterior. Si fue un reembolso, gestionarlo manualmente.
6. Probar de nuevo con la misma entrada y revisar la nueva traza.
7. Recién ahí volver a activar la herramienta y actualizar este documento si algo cambió.