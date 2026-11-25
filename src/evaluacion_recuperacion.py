import sys
from datetime import date
from rag_indexer import cargar_vectorstore


def precision_at_k(ids_recuperados: list[str], ids_relevantes: set[str]) -> float:
    """
    ids_recuperados los que me trajo el retriever
    De los 'k' chunks que me trajo el retriever, ¿qué fracción realmente sirve?
    Devuelve 0.0 si el retriever no devolvió ningún id
    """
    if not ids_recuperados:
        return 0.0
    
    #Recorro uno por uno cada ID que devolvió el retriever, si acaso existe en ids_relevantes lo agrego a la lista de acertados
    acertados = [i for i in ids_recuperados if i in ids_relevantes] 

    return len(acertados) / len(ids_recuperados)

def recall_at_k(ids_recuperados: list[str], ids_relevantes: set[str]) -> float | None:
    """
    Exhaustividad
    De todos los chunks relevantes que existen en mi corpus, ¿qué fracción logré rescatar?
    Devuelve None si la pregunta no tiene respuesta en corpus (ids_relevantes es vacío)
    """
    if not ids_relevantes:
        return None
    
    acertados = [i for i in ids_recuperados if i in ids_relevantes]
    return len(acertados) / len(ids_relevantes)

def f1_score(precision: float, recall: float | None) -> float:
    """
    Media armónica entre precisión y exhaustividad: equilibrio entre ambos para comparar
    configuraciones distintas de k o chunk_size.
    """
    if recall is None or (precision + recall) == 0:
        return 0.0
    
    return 2 * precision * recall / (precision + recall)

def promediar(valores) -> float:
    """Promedio que ignora los None (preguntas sin respuesta) y evita dividir por cero."""
    validos = [v for v in valores if v is not None]
    return sum(validos) / len(validos) if validos else 0.0

def evaluar_recuperacion(retriever, casos: list[dict], k: int = 3):
    """
    Correr cada caso del conjunto de evaluaciones contra el retriever real de Chroma
    y va a calcular precisión, recall y F1
    """
    resultados = []

    for caso in casos:
        #1.- Consultamos al retriever, cuáles son los chunks que me regresa la invocación. SI GASTA TOKENS
        chunks = retriever.invoke(caso["pregunta"])

        #2.- Extraer los IDs
        ids_recuperados = [c.id for c in chunks]

        #3.- Calculamos las métricas
        p = precision_at_k(ids_recuperados, caso["ids_relevantes"])
        r = recall_at_k(ids_recuperados, caso["ids_relevantes"])
        f1 = f1_score(p, r)

        #4.- Agregar esas métricas a los resultados
        resultados.append({
            "pregunta": caso["pregunta"],
            "ids_recuperados": ids_recuperados,
            "precision": p,
            "recall": r,
            "f1": f1
        })
    
    return resultados

def guardar_reporte(ruta_archivo: str, resultados: list[dict], k: int, chunk_size: int = 200, chunk_overlap: int = 30):
    """Guarda el registro en un .txt para compararlo cuando cambies k o chunk_size."""
    with open(ruta_archivo, "w", encoding="utf-8") as archivo:
        archivo.write(f"Fecha: {date.today()}\n")
        archivo.write(f"Configuracion: k={k}, chunk_size={chunk_size}, chunk_overlap={chunk_overlap}\n\n")

        for r in resultados:
            recall_txt = "n/a" if r["recall"] is None else f"{r['recall']:.2f}"
            archivo.write(f"P={r['precision']:.2f} | R={recall_txt} | F1={r['f1']:.2f} | {r['pregunta']}\n")

        archivo.write(
            f"\npromedio -> precision: {promediar(r['precision'] for r in resultados):.3f}"
            f"  recall: {promediar(r['recall'] for r in resultados):.3f}\n"
        )
    print(f"\nReporte guardado en '{ruta_archivo}'")

if __name__ == "__main__":
    CARPETA_DB = "vectorstore"  # índice con ids explícitos doc0..doc18 (creado con indexar_con_ids.py)
    # Uso: python evaluacion_recuperacion.py   -> k=3
    #      python evaluacion_recuperacion.py 5 -> k=5
    K = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    vs = cargar_vectorstore(CARPETA_DB)
    print(f"Indice '{CARPETA_DB}' con {vs._collection.count()} chunks | k={K}\n")

    retriever = vs.as_retriever(search_kwargs={"k": K})

    casos_evaluacion = [
        # Caso 1: Cubre la Sección 1 del manual (Política de Reintentos ante TimeoutError)
        {
            "pregunta": "¿Cuántos intentos hace el cliente ante un TimeoutError y cuánto espera entre cada uno?",
            "ids_relevantes": {
                "doc2", # Explica TimeoutError y códigos 502, 503, 504
                "doc3", # Indica el máximo de 3 intentos y espera exponencial
                "doc4", # Detalla los segundos (2s, 4s, 8s)
            }
        },
        # Caso 2: Cubre la Sección 2 del manual (Errores de Autenticación y cómo resolverlos)
        {
            "pregunta": "¿Qué ocurre cuando hay un error 401 o 403 de credenciales inválidas y cómo se soluciona?",
            "ids_relevantes": {
                "doc7", # Indica que 401/403 no reintentan y fallan de inmediato
                "doc8", # Indica que arroja AuthenticationError
                "doc9", # Solución: revisar API_KEY y vigencia de 24h
            }
        },
        # Caso 3: Cubre la Sección 3 del manual (Límites de Tasa / Rate Limiting 429)
        {
            "pregunta": "¿Cuál es el límite de peticiones por minuto y qué pasa si se excede?",
            "ids_relevantes": {
                "doc11", # Máximo 60 peticiones por minuto por clave
                "doc12", # El servidor responde con HTTP 429 Too Many Requests
                "doc13", # La cabecera Retry-After indica los segundos de pausa
            }
        },
        # Caso 4: Cubre la Sección 4 del manual (Control de Costos y Créditos de Sesión)
        {
            "pregunta": "¿Cuántas unidades de crédito consumen las consultas de lectura y las de escritura?",
            "ids_relevantes": {
                "doc16", # Solo lectura: 1 unidad por cada 100 registros
                "doc17", # Escritura y actualización: 5 unidades por transacción
            }
        },
        # Casos 5 a 11: preguntas puntuales, con un solo chunk relevante cada una
        {"pregunta": "¿Qué excepción se lanza si la conexión no se restablece después del tercer intento?",
         "ids_relevantes": {"doc5"}},
        {"pregunta": "¿Cuánto dura la vigencia del token de acceso?",
         "ids_relevantes": {"doc9"}},
        {"pregunta": "¿Qué permisos debe tener la cuenta emisora sobre la colección?",
         "ids_relevantes": {"doc10"}},
        {"pregunta": "¿Qué debe hacer el cliente para evitar el bloqueo temporal de su dirección IP?",
         "ids_relevantes": {"doc14"}},
        {"pregunta": "¿Dónde se contabiliza el consumo computacional de cada llamada?",
         "ids_relevantes": {"doc15"}},
        {"pregunta": "¿Qué pasa al cerrar la sesión con client.close()?",
         "ids_relevantes": {"doc18"}},
        {"pregunta": "¿Qué cabecera indica cuántos segundos esperar antes de volver a enviar tráfico?",
         "ids_relevantes": {"doc13"}},
        # Caso 12: pregunta sin respuesta en el corpus (recall n/a)
        {"pregunta": "¿La API permite pagos con criptomonedas?",
         "ids_relevantes": set()},
    ]

    resultados = evaluar_recuperacion(retriever, casos_evaluacion, K)

    for r in resultados:
        recall_txt = "n/a" if r["recall"] is None else f"{r['recall']:.2f}"
        print(f"P={r['precision']:.2f} | R={recall_txt} | F1={r['f1']:.2f} | {r['pregunta']} | {r['ids_recuperados']}")
    print(f"\npromedio -> precision: {promediar(r['precision'] for r in resultados):.3f}"
          f"  recall: {promediar(r['recall'] for r in resultados):.3f}")

    # k=3 va a resultados_evaluacion.txt; otros k a su propio archivo, sin sobrescribir
    nombre_archivo = "resultados_evaluacion.txt" if K == 3 else f"resultados_evaluacion_k{K}.txt"
    guardar_reporte(nombre_archivo, resultados, K)

    """
    Precisión: Fórmula: Verdaderos Positivos / (Verdaderos Positivos + Falsos Positivos) 

    Exhaustividad (recall ) :
    Fórmula: Verdaderos Positivos / (Verdaderos Positivos + Falsos Negativos)
    """