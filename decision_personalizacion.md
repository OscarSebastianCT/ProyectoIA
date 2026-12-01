# Decision de personalizacion

## 1. El problema
La oficina y la gerencia necesitan consultar el manual de formularios de Eskuad y otros documentos de la obra que cambian cada semana o mes, y cada respuesta tiene que decir de donde sale, gastando lo menos posible.

## 2. Resultado del metodo de decision
- RAG: 5 puntos
- PEFT: 1 puntos
- Fine-tuning completo: 0 puntos

Mis respuestas y la evidencia de cada una:
- informacion_cambia_seguido = True: el manual se corrige cuando cambian las plantillas y los Excel de registros se actualizan cada semana o mes.
- problema_de_formato_o_tono = False: revise las 4 respuestas guardadas en `registro_latencia_costo_rag.jsonl` y las 4 citan con [1], [2] y responden en español. No llegue a 20 respuestas, asi que lo vuelvo a revisar cuando tenga mas.
- dataset_grande_y_de_calidad = False: tengo 13 preguntas de evaluacion (`src/evaluador_rag.py`), lejos de 200 ejemplos etiquetados.
- presupuesto_limitado_o_iterar_rapido = True: trabajo en mi notebook sin GPU y puedo pagar 0 entrenamientos.
- necesita_multiples_variantes = False: es un solo asistente para oficina y gerencia.

## 3. Tecnica elegida y por que
Elijo RAG, que gano sin empate. Lo mas importante en mi caso es que la misma pregunta puede tener otra respuesta el mes siguiente (por ejemplo cuantos trabajos tiene una cuadrilla), y con RAG solo reindexo, mientras que un modelo entrenado se aprende el dato viejo. Ademas no tengo ejemplos ni GPU para entrenar, y RAG me deja citar el archivo y la seccion del manual.

Probe cambiar la respuesta que mas dudas me dio (problema de formato a True): PEFT sube a 3 puntos, pero RAG sigue en 5, porque mi problema principal es que la informacion cambia, no el formato.

## 4. Que necesitarias para ejecutarla
Hoy tengo indexado 1 documento: `manual_eskuad.txt` (6 secciones, 24 chunks). Me falta indexar 1 fuente mas: el Excel de registros de mantenimiento (`data/registros_prueba.xlsx`, 79 filas), para preguntas de detalle de un trabajo. Los conteos de ese Excel los sigue haciendo el agente con pandas, porque el numero tiene que ser exacto. Para el manual no necesito nada mas, solo reindexarlo cada vez que lo edito.