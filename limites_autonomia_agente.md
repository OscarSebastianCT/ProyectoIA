# Límites de autonomía: Agente de consultas de mantenimiento de vía

Mi agente está en `src/agente_con_memoria.py` y es parte de mi miniproyecto: que la gerencia y las jefaturas de una constructora puedan preguntar cosas como "¿cuántos trabajos hizo Julio Varela?" sin tener que filtrar el Excel a mano. Trabaja con `data/registros_prueba.xlsx` (79 registros de mantenimiento de vía).

Partí del agente de envíos del Bloque 23 y lo adapté a mi proyecto. Las herramientas de envíos siguen en el archivo, pero ya no están en la lista `herramientas`, así que el agente no las usa. Igual que en mi decisión de arquitectura, el modelo no cuenta nada: solo elige los filtros, y el conteo lo hace pandas.

## Herramientas y nivel de riesgo

- `contar_registros`: bajo (solo lee el Excel y cuenta con pandas según persona, cuadrilla o ramal; no modifica nada)
- `listar_valores`: bajo (solo muestra los valores que existen en una columna; sirve para preguntas ambiguas como "Pampa", que es ramal y también cuadrilla)
- `exportar_reporte`: medio (crea un Excel nuevo en `data/reportes/`; el nombre lleva fecha y hora, así que nunca sobrescribe otro, y se revierte borrando el archivo)
- `enviar_reporte_gerencia`: alto (una vez enviado a gerencia no se puede retirar, y se usa para tomar decisiones: si el reporte dice 24 trabajos cuando fueron 22, nadie se va a dar cuenta)

## Herramientas que requieren aprobación humana

- `enviar_reporte_gerencia`: sí. Antes de enviar llama a `esperar_aprobacion`, que muestra el archivo, la cantidad de registros y el mensaje. Si el supervisor no responde `s` en 15 segundos, no se envía.
  - Le puse además un límite: solo se pueden enviar reportes que existen en `data/reportes`, es decir, que salieron de `exportar_reporte`. Así el número que llega a gerencia siempre lo calculó pandas y no puede ser uno inventado por el modelo.

No le puse aprobación a `exportar_reporte`, porque solo crea un archivo local que se puede borrar, y la reviso en las trazas. Las dos de riesgo bajo tampoco la necesitan. Si pidiera aprobación para todo, el supervisor dejaría de fijarse en lo que sí importa, que es lo que llega a gerencia.

Verifiqué en el código que la aprobación esté implementada:

```
Select-String -Path src\agente_con_memoria.py -Pattern "esperar_aprobacion\("

61:def esperar_aprobacion(mensaje: str, tiempo_limite_segundos: int = 15) -> bool:
192:    aprobado = esperar_aprobacion(mensaje, tiempo_limite_segundos=15)
290:    aprobado = esperar_aprobacion(texto, tiempo_limite_segundos=15)
```

La línea 290 está dentro de `enviar_reporte_gerencia`, la única herramienta de riesgo alto que usa el agente. La línea 192 es de `generar_reembolso`, de la versión de envíos, que quedó en el archivo pero ya no está en la lista de herramientas.

Cosas que todavía no están resueltas:
- El envío a gerencia es simulado (un `print`); todavía no manda un correo real.
- Los filtros buscan texto dentro de la celda. Si alguien pregunta solo por "Juan", se suman Juan Pincheira y Juan Hidalgo sin avisar.
- Hay 2 registros sin persona y 5 sin cuadrilla, que no aparecen al filtrar por esas columnas.
- Las aprobaciones se guardan en una lista en memoria y se pierden al cerrar el programa.
- Los reportes se acumulan en `data/reportes`; nadie los borra.

## Revisión de trazas

- Frecuencia: los envíos a gerencia los reviso el mismo día; el resto de las trazas, una vez por semana.
- Qué busco:
  - que se exporte o se envíe un reporte sin que el usuario lo haya pedido;
  - una respuesta con un número que no aparece en la `observacion` de `contar_registros` (el modelo contando por su cuenta);
  - filtros demasiado cortos o ambiguos (por ejemplo, solo "Juan" o solo "Pampa") que puedan mezclar registros;
  - argumentos inventados (personas o ramales que no están en el Excel);
  - la misma herramienta llamada varias veces seguidas.

Corrí el agente con una prueba por herramienta. `trazas_agente.jsonl` quedó con 4 líneas y 1 de `enviar_reporte_gerencia`:

| Sesión | Herramienta | Resultado |
|---|---|---|
| jefatura_01 | contar_registros | Julio Varela: 22 registros |
| jefatura_02 | listar_valores | 6 ramales, RPPAL-BAJA con 53 |
| gerencia_01 | exportar_reporte | Julio Varela en RPAMPA: 5 registros, guardado en `data/reportes` |
| gerencia_01 | enviar_reporte_gerencia | Aprobado con `s`, enviado (simulado) |

En la revisión, todas las herramientas se usaron cuando correspondía, y los números (22, 53 y 5) son los mismos que calculé con pandas en mi decisión de arquitectura. El envío usó el reporte correcto porque estaba en la misma sesión, así que la memoria funcionó.

Algo que tengo que anotar: estas pruebas las corrí con `gemini-3.5-flash-lite`, porque se me acabó la cuota diaria gratuita de `gemini-3.6-flash` (20 peticiones al día) y antes me dio errores 503. En mi decisión de arquitectura había descartado ese modelo porque contaba mal, pero como ahora el que cuenta es pandas, el modelo lite acertó todo. Además agregué un `try/except` en las pruebas para que el programa no se caiga si la API falla.

## Qué hacer ante un comportamiento inesperado

1. Desactivar la herramienta que falló (sacarla de la lista `herramientas`).
2. Si ya se envió un reporte equivocado a gerencia, avisar directamente a gerencia con el número correcto, porque el envío no se puede retirar.
3. Buscar la interacción en `trazas_agente.jsonl` por `session_id` y fecha.
4. Ver en qué paso se equivocó: la herramienta elegida, los filtros o la respuesta final.
5. Corregir según el caso:
   - si eligió mal la herramienta, cambiar su descripción;
   - si usó filtros ambiguos o inventados, mejorar las descripciones de los `Field` o usar `listar_valores` antes;
   - si dio un número distinto al de la herramienta, ajustar el prompt del sistema.
6. Si fue un reporte exportado por error, borrar el archivo de `data/reportes`.
7. Probar de nuevo con la misma pregunta y revisar la nueva traza.
8. Recién ahí volver a activar la herramienta y actualizar este documento si algo cambió.