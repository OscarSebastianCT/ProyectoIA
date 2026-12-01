## Cómo instalar y ejecutar (Windows, PowerShell)

1. Clona el repositorio y entra a la carpeta:
   git clone https://github.com/OscarSebastianCT/ProyectoIA.git
   cd ProyectoIA

2. Crea y activa el entorno virtual:
   python -m venv venv
   venv\Scripts\activate

3. Instala las dependencias:
   pip install -r requirements.txt

4. Crea tu archivo .env a partir de la plantilla:
   copy .env.example .env
   Abre .env y escribe tu propia llave de Gemini en la línea GEMINI_API_KEY=
   (la llave se obtiene en https://aistudio.google.com/api-keys)

5. Ejecuta el proyecto:
   python src/consumir_gemini.py       # prueba de conexión con Gemini
   python src/consistencia.py          # prueba de consistencia del banco de prompts

## Estructura de carpetas

- `src/` : código fuente (módulo de consumo de la API, evaluación de modelos, prueba de consistencia).
- `src/prompts/` : banco de prompts y `registro_resultados.json` con los resultados de consistencia.
- `docs/` : diagrama de arquitectura y decisión de modelo.
- `tests/` : pruebas (se usarán más adelante en el programa).
- `requirements.txt` : dependencias del proyecto.
- `.env.example` : plantilla de variables de entorno, sin valores reales.
- `.gitignore` : excluye el entorno virtual y el archivo `.env`.

## Reglas del proyecto

- Ningún secreto (contraseña, llave de API, token) va escrito en el código ni en archivos que se suban al repositorio.
- Cada proyecto tiene su propio entorno virtual.
- Todo el trabajo vive en un repositorio de GitHub.

## Registro del ensayo de instalación limpia

- Fecha: 25/10/2026
- Encontrado: El .env.example usaba el nombre API_KEY, pero el código espera GEMINI_API_KEY; al instalar desde cero la petición fallaba con error 400.
- Corregido: Se cambió el nombre de la variable en .env.example a GEMINI_API_KEY.
- Resultado tras la corrección: Clonado, entorno virtual e instalación de dependencias funcionan desde cero; la ejecución requiere una llave válida de Gemini en el archivo .env.
## Gate 2: asistente RAG del manual de Eskuad

Responde dudas sobre los formularios de Eskuad usando `manual_eskuad.txt` y dice de qué sección del manual sale cada respuesta.

### Cómo usarlo

Con el entorno activo y la llave en `.env` (pasos 1 a 4 de arriba):

1. Crear el índice del manual (solo la primera vez gasta tokens):

       python src/rag_indexer.py

2. Hacer las consultas de prueba:

       python src/registro_rag.py

   Cada respuesta sale en pantalla con su cita, por ejemplo `[1]`, y un `trace_id`.

### Dónde ver cada cosa

| Qué | Comando | Dónde queda |
|---|---|---|
| Logs de cada consulta (con trace_id) | `python src/registro_rag.py` | `rag_logs.jsonl` |
| Costo y latencia por consulta | `python src/registro_rag.py` | `registro_latencia_costo_rag.jsonl` |
| Versiones del prompt y cuál está activa | `python src/registro_prompts.py` | `docs/registro_prompts.json` y `docs/prompt_activo.json` |
| Aprobar una versión nueva del prompt | `python src/grafo_supervision.py` | `docs/prompt_activo.json` |
| Prueba del filtro de prompt injection | `python src/prevencion_prompt_inyection.py` | `docs/resultado_filtro_inyeccion.txt` |
| Precisión y exhaustividad | `python src/evaluador_rag.py` | `resultados_evaluacion_rag.txt` |
| Matriz de riesgos | `python src/matriz_riesgos.py` | `docs/matriz_riesgos.md` |
| Por qué elegí RAG | `python src/decision.py` | `decision_personalizacion.md` |

Los logs no guardan el texto de las preguntas ni de las respuestas, solo el largo y una huella.

### Costo y latencia (corrida del 01/12/2026)

| Pregunta | k | Tokens entrada | Tokens salida | Costo USD | Tiempo |
|---|---|---|---|---|---|
| Requisitos para enviar un formulario | 3 | 270 | 43 | 0.000189 | 2,99 s |
| Formularios llenados sin señal | 3 | 286 | 66 | 0.000251 | 4,69 s |
| Quién sube el reporte a SAP | 3 | 257 | 31 | 0.000155 | 2,99 s |
| Requisitos para enviar un formulario | 6 | 368 | 42 | 0.000215 | 3,09 s |

En promedio cada consulta cuesta USD 0.0002 y demora 3,6 s (con k=3).

### Notas

- El RAG usa `gemini-3.5-flash-lite`. En mi decisión de arquitectura elegí `gemini-3.6-flash` porque contaba bien, pero aquí el modelo no cuenta, solo resume el manual con citas, así que uso el más barato y rápido. Los conteos del Excel los hace el agente con pandas (`src/agente_con_memoria.py`).
- `manual_de_usuario.txt` es material de práctica de las clases; el corpus del proyecto es `manual_eskuad.txt`.