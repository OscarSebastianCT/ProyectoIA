import time
import json
from contextlib import contextmanager
from datetime import datetime, timezone

from langchain_google_genai import ChatGoogleGenerativeAI

# Reutiliza lo que ya está en rag_indexer.py 
from rag_indexer import cargar_vectorstore, formatear_contexto

CARPETA_DB = "vectorstore"
MODELO_CHAT = "gemini-3.6-flash" 
ARCHIVO_REGISTROS = "registros_latencia_costo.jsonl"

PROMPT_TEMPLATE = """Responde la pregunta usando SOLO el contexto de abajo. Cita la \
fuente de cada afirmacion con su numero entre corchetes, como [1]. Si el contexto no \
alcanza para responder, dilo explicitamente en vez de inventar.

Contexto:
{contexto}

Pregunta: {pregunta}

Respuesta:"""


@contextmanager
def medir(tiempos, etapa):
    inicio = time.perf_counter()
    yield
    tiempos[etapa] = time.perf_counter() - inicio


def registrar_consulta(pregunta, vectorstore, chat_model, k=3):
    """Corre una consulta RAG real, midiendo el tiempo de cada etapa
    (embed, busqueda, generacion) y los tokens reales de la respuesta."""
    tiempos = {}

    # Etapa 1: convertir la pregunta en vector (llamada real a Gemini)
    with medir(tiempos, "embed"):
        vector_pregunta = vectorstore.embeddings.embed_query(pregunta)

    # Etapa 2: buscar los k chunks más cercanos en Chroma (local)
    with medir(tiempos, "busqueda"):
        chunks = vectorstore.similarity_search_by_vector(vector_pregunta, k=k)

    contexto, _citas = formatear_contexto(chunks)
    prompt = PROMPT_TEMPLATE.format(contexto=contexto, pregunta=pregunta)

    # Etapa 3: generar la respuesta (llamada real a Gemini)
    with medir(tiempos, "generacion"):
        respuesta = chat_model.invoke(prompt)

    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "pregunta": pregunta,
        "k": k,
        "tiempos_ms": {etapa: round(s * 1000, 2) for etapa, s in tiempos.items()},
        "tiempo_total_ms": round(sum(tiempos.values()) * 1000, 2),
        "tokens": dict(respuesta.usage_metadata) if respuesta.usage_metadata else None,
    }


if __name__ == "__main__":
    vectorstore = cargar_vectorstore(CARPETA_DB)
    chat_model = ChatGoogleGenerativeAI(model=MODELO_CHAT)

    total_chunks = vectorstore._collection.count()
    if total_chunks == 0:
        raise SystemExit(f"'{CARPETA_DB}' no tiene chunks: ejecuta desde la raíz del proyecto.")
    print(f"Vectorstore '{CARPETA_DB}' cargado con {total_chunks} chunks.\n")

    # Tres preguntas del conjunto de evaluación del Bloque 27
    preguntas = [
        "¿Cuántos intentos hace el cliente ante un TimeoutError y cuánto espera entre cada uno?",
        "¿Qué ocurre cuando hay un error 401 o 403 de credenciales inválidas y cómo se soluciona?",
        "¿Cuántas unidades de crédito consumen las consultas de lectura y las de escritura?",
    ]

    # Prueba 1: tres preguntas distintas con k=3
    # Prueba 2: la primera pregunta repetida con k=6 (para comparar con k=3)
    corridas = [(p, 3) for p in preguntas] + [(preguntas[0], 6)]

    for pregunta, k in corridas:
        try:
            registro = registrar_consulta(pregunta, vectorstore, chat_model, k=k)
        except Exception as error:
            print(f"Error en '{pregunta}' (k={k}): {error}\n")
            continue
        print(json.dumps(registro, indent=2, ensure_ascii=False))
        with open(ARCHIVO_REGISTROS, "a", encoding="utf-8") as f:
            f.write(json.dumps(registro, ensure_ascii=False) + "\n")
        time.sleep(2)  # pausa entre consultas para evitar el error 429 (no se mide)

    print(f"\nListo. Registros guardados en {ARCHIVO_REGISTROS}")