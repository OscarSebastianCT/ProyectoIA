import time #Latencia
import json #Registrar en jsonl la info
import uuid #para crear el trace_id de cada consulta
from contextlib import contextmanager #administrador de contexto: ejecuta antes, durante y después de hacerse una acción
from datetime import datetime, timezone
from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI #Modelo para instanciar gemini

from rag_indexer import cargar_o_indexar
from prevencion_prompt_inyection import construir_mensajes, IntentoDeInyeccionError #filtro de inyeccion que hice en el bloque 31
from registro_prompts import registro as historial_prompts, obtener_activa #versiones del prompt del bloque 32
from logs_rag import logger, trace_id_var, generar_huella #logs en json con trace_id del bloque 31

load_dotenv()

MODELO = "gemini-3.5-flash-lite"

#Ya no escribo el prompt aqui, lo saco de registro_prompts.py
#solo uso la version que aprobe con grafo_supervision.py
def prompt_activo() -> tuple[str, str]:
    #devuelve la huella y el texto del prompt aprobado, si no hay ninguno se detiene
    huella = obtener_activa()
    if huella is None:
        raise SystemExit("No hay prompt aprobado, primero corre python src/grafo_supervision.py")
    texto = next(v["texto"] for v in historial_prompts.versiones if v["huella"] == huella)
    return huella, texto

def aprox_tokens(texto: str) -> int:
    return len(texto) // 4

#Latencia
@contextmanager #Administrador de contexto
def medir(tiempos: dict, etapa: str):
    """
    Cronometrar bloques de código (sin "ensuciar" la lógica)
    Uso:
        with medir(tiempos, "nombre_etapa"): #ej: "embedding_y_consulta"
            #Codigo que quiero medir
            retriever = vs.as_retriever....
            chunks = ....
    """
    #1.- ANTES del bloque with
    inicio = time.perf_counter() #empiezo a contar el tiempo

    #2.- PAUSA (yield): le cede el control al código que puse en el bloque de código dentro del with
    yield

    #3.- DESPUÉS del bloque with: cuando el código termina, vuelvo aquí y detengo el tiempo
    tiempos[etapa] = time.perf_counter() - inicio #Tiempo total en el que se ejecutó esa etapa/tarea

#Calculo de costos (tokens_entrada, tokens_salida, tarifa_entrada, tarifa_salida)
def calcular_costo(tokens_entrada: int, tokens_salida: int, tarifa_entrada_x1M: float = .3, tarifa_salida_x1M: float = 2.5) -> float:
    """
    Calcula el costo monetario real de la consulta con contexto de mi RAG
    """
    costo_entrada = (tokens_entrada / 1000000) * tarifa_entrada_x1M
    costo_salida = (tokens_salida / 1000000) * tarifa_salida_x1M

    return round(costo_entrada + costo_salida, 6)

#Registrar consulta
def registrar_consulta(vectorstore, pregunta: str, k: int = 3) -> dict:
    """
    Ejecutar de punta a punta el proceso completo con RAG. (Recuperación + Prompt con contexto + Generación con Gemini),
    Medir la latencia de cada etapa y extraer los tokens consumidos (reales) y el costo de esto
    """
    tiempos = {} #Es donde voy a almacenar la latencia de cada etapa
    huella_prompt, texto_prompt = prompt_activo()

    #un trace_id por consulta, asi todos los logs de esta pregunta quedan unidos
    token = trace_id_var.set(f"trace-{uuid.uuid4().hex[:8]}")
    try:
        return _consulta(vectorstore, pregunta, k, tiempos, huella_prompt, texto_prompt)
    finally:
        trace_id_var.reset(token)


def _consulta(vectorstore, pregunta, k, tiempos, huella_prompt, texto_prompt):
    #en los logs no guardo el texto de la pregunta, solo el largo y la huella
    logger.info("consulta_recibida", extra={"extra_data": {
        "pregunta_len": len(pregunta), "pregunta_hash": generar_huella(pregunta), "version_prompt": huella_prompt}})

    chat_model = ChatGoogleGenerativeAI(model=MODELO)
    
    #Etapa 1: Embed y la busqueda vectorial (Consulta a mi VS) - Acción Local
    with medir(tiempos, "embed_y_busqueda"):
        retriever = vectorstore.as_retriever(search_kwargs={"k": k})
        chunks = retriever.invoke(pregunta) #busqueda vectorial con Chroma
    logger.info("documentos_recuperados", extra={"extra_data": {"n": len(chunks), "ids": [c.id for c in chunks]}})

    #Etapa 2: Armado del prompt (agregando el contexto/chunks formateados) - Acción Local
    #construir_mensajes revisa la pregunta y los chunks, saca los sospechosos y arma system + human
    with medir(tiempos, "armado_prompt"):
        try:
            mensajes, citas, descartados = construir_mensajes(pregunta, chunks, texto_prompt)
        except IntentoDeInyeccionError:
            #si la pregunta trae inyeccion no llamo al modelo
            logger.warning("pregunta_bloqueada", extra={"extra_data": {"pregunta_hash": generar_huella(pregunta)}})
            return {"timestamp": datetime.now(timezone.utc).isoformat(), "trace_id": trace_id_var.get(),
                    "pregunta_hash": generar_huella(pregunta), "version_prompt": huella_prompt, "bloqueada": True}
    if descartados:
        logger.warning("documentos_descartados", extra={"extra_data": {"n": len(descartados)}})

    #Etapa 3: Generación de la respuesta con Gemini
    with medir(tiempos, "generacion"):
        respuesta = chat_model.invoke(mensajes)
    
    #respuesta tiene usage_metadata -> tokens se gastaron. 
    #respuesta["usage_metadata"]["input_tokens"], respuesta["usage_metadata"]["output_tokens"]
    tokens_reales = dict(respuesta.usage_metadata) if respuesta.usage_metadata else None

    costo_usd = None

    if tokens_reales:
        costo_usd = calcular_costo(
            tokens_entrada = tokens_reales.get("input_tokens", 0),
            tokens_salida = tokens_reales.get("output_tokens", 0), #output_tokens YA INCLUYE tokens de razonamiento
            tarifa_entrada_x1M = .3,
            tarifa_salida_x1M = 2.5
        )
    
    texto_respuesta = respuesta.text #solo el texto, sin la "signature" que manda gemini
    logger.info("consumo_llm", extra={"extra_data": {
        "modo": "gemini", "modelo": MODELO,
        "input_tokens": (tokens_reales or {}).get("input_tokens"),
        "output_tokens": (tokens_reales or {}).get("output_tokens"),
        "costo_usd": costo_usd, "respuesta_len": len(texto_respuesta),
        "respuesta_hash": generar_huella(texto_respuesta)}})

    print(f"[{trace_id_var.get()}] respuesta: {texto_respuesta}") #la respuesta la muestro en pantalla, no la guardo

    #Factor crecimiento: comparación de cuánto creció el texto de entrada vs la pregunta solita
    largo_prompt = sum(len(m.content) for m in mensajes) #System + Human
    factor_crecimiento = round(largo_prompt / len(pregunta), 1)

    #Construir el diccionario con toda la info que obtuvimos
    registro = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "trace_id": trace_id_var.get(),
        "pregunta_len": len(pregunta),              #ya no guardo la pregunta, solo largo y huella
        "pregunta_hash": generar_huella(pregunta),
        "modo": "gemini",                           #consumo real (no simulado)
        "k": k,
        "version_prompt": huella_prompt,         #que version del prompt se uso
        "chunks_descartados": len(descartados),  #cuantos chunks saco el filtro
        "respuesta_len": len(texto_respuesta),      #lo mismo con la respuesta
        "respuesta_hash": generar_huella(texto_respuesta),
        "citas_disponibles": citas,
        "tiempo_ms": {etapa: round(seg * 1000, 2) for etapa, seg in tiempos.items()},
        "tiempo_total_ms": round(sum(tiempos.values()) * 1000, 2),
        "factor_crecimiento": f"{factor_crecimiento}x",
        "tokens": tokens_reales,
        "costo_estimado_usd": f"{costo_usd:.6f}"
    }

    return registro

def guardar_registro_jsonl(registro: dict, ruta_archivo: str = "registro_latencia_costo_rag.jsonl"):
    """
    Guarda cada corrida/registro generado y lo agrega a un json
    """
    with open(ruta_archivo, "a", encoding="utf-8") as f: #agrego al final del archivo
        f.write(json.dumps(registro, ensure_ascii=False)+"\n")
    
    print(f"Registro guardado en {ruta_archivo}")

if __name__ == "__main__":
    K = 3
    vs, estado = cargar_o_indexar()  #1ra vez: crea el índice | siguientes: lo reutiliza sin gastar tokens

    #Preguntas del conjunto de evaluación del Bloque 27 (evaluador_rag.py)
    preguntas = [
        "¿Qué requisitos debe cumplir un formulario para poder enviarse?",
        "¿Qué pasa con los formularios que se llenan sin señal?",
        "¿Quién sube el reporte a SAP para cerrar la orden de trabajo?",
    ]

    #Prueba 1: 3 preguntas distintas con k=3
    #Prueba 2: la primera pregunta repetida con k=6, para comparar input_tokens con k=3
    corridas = [(p, K) for p in preguntas] + [(preguntas[0], 6)]

    # tiempos = {}
    # with medir(tiempos, "embed_y_busqueda"):
    #     retriever = vs.as_retriever(search_kwargs={"k": K})
    #     chunks = retriever.invoke(pregunta)

    # contexto, citas = formatear_contexto(chunks)
    # prompt_con_rag = PROMPT_TEMPLATE.format(contexto=contexto, pregunta=pregunta) #Prompt con los chunks que recibimos de vs y la pregunta

    # print(f"Pregunta sola. Caracteres: {len(pregunta)}. Tokens Aprox: {aprox_tokens(pregunta)}")
    # print(f"Prompt con RAG. Caracteres: {len(prompt_con_rag)}. Tokens Aprox: {aprox_tokens(prompt_con_rag)}") #Ya incluye chunks
    # print("Factor de crecimiento:", round(len(prompt_con_rag) / len(pregunta), 1), "x")

    # print("Tiempos:", tiempos)

    for pregunta, k in corridas:
        registro = registrar_consulta(vs, pregunta, k)
        print(registro)
        guardar_registro_jsonl(registro)
        time.sleep(2) #pausa entre consultas para evitar el error 429 (no se mide)

    """
    #Flujo normal:
    #Etapa 1: Embed y la busqueda vectorial (Consulta a mi VS) - Acción Local
    retriever = vectorstore.as_retriever(search_kwargs={"k": k})
    chunks = retriever.invoke(pregunta) #busqueda vectorial con Chroma

    #Etapa 2: Armado del prompt (agregando el contexto/chunks formateados) - Acción Local
    contexto, citas = formatear_contexto(chunks)
    prompt = PROMPT_TEMPLATE.format(contexto=contexto, pregunta=pregunta)

    #Etapa 3: Generación de la respuesta con Gemini
    respuesta = chat_model.invoke(prompt)
    """