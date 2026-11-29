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
    print(f"\nReporte guardado en '{ruta_archivo}'")

if __name__ == "__main__":
    CARPETA_DB = "vectorstore_ejemplo"
    K = 3
    vs = cargar_vectorstore(CARPETA_DB)

    pregunta = "¿Qué hago si un formulario no aparece en la oficina?"
    ids_relevantes = {"805d8fec-9b44-42d7-bbc2-3990aa99418d"}

    retriever = vs.as_retriever(search_kwargs={"k": K})
    chunks = retriever.invoke(pregunta) #Consulta
    print(chunks)
    ids_recuperados = [c.id for c in chunks]

    precision = precision_at_k(ids_recuperados, ids_relevantes)
    print("Precision: ", precision)

    exhaustividad = recall_at_k(ids_recuperados, ids_relevantes)
    print("Exhaustividad: ", exhaustividad)

    f1 = f1_score(precision, exhaustividad)
    print("F1 Score: ", f1)

    casos_evaluacion = [
        # Caso 1: Sección 1 del manual (Alcance: formularios que cubre el sistema)
        {
            "pregunta": "¿Qué formularios cubre el sistema?",
            "ids_relevantes": {
                "3a983ffd-4e7e-4dad-918c-b2382b6593e7", # Soldaduras aluminotérmicas, eléctricas, enlaces...
                "61b215d4-fd8b-4045-a601-451446ce99ea", # ...emergencia, riel quebrado, fallas, geometría
            }
        },
        # Caso 2: Sección 2 del manual (Roles y responsabilidades)
        {
            "pregunta": "¿Cuáles son los roles del sistema y qué hace cada uno?",
            "ids_relevantes": {
                "e07a6160-272a-41ca-81c8-fdbb58212b43", # Jefe de grupo: completa el formulario en terreno
                "9228961d-4576-4dfc-925f-afeb396b33de", # Oficina o digitador: revisa, descarga PDF, carga en SAP
                "62c5d7f3-2dd9-45ab-8f99-86e5029058e2", # Soporte: plantillas, usuarios e incidencias
            }
        },
        # Caso 3: Secciones 3 y 6 del manual (Requisitos para enviar un formulario)
        {
            "pregunta": "¿Qué requisitos debe cumplir un formulario para poder enviarse?",
            "ids_relevantes": {
                "cd49ab96-9d79-4c3d-b055-86afafae7633", # Campos con asterisco obligatorios
                "66cce2da-5cf0-4b4b-a01f-0f6031fada49", # Mínimo dos fotografías
                "adcc43a6-7540-4833-bf01-81cbe450f037", # No permite enviarse: revisar campos y fotos
            }
        },
        # Caso 4: Sección 4 del manual (Trabajo sin señal y sincronización)
        {
            "pregunta": "¿Qué pasa con los formularios que se llenan sin señal?",
            "ids_relevantes": {
                "5a0b4dbc-4058-491c-879a-2d54d312e284", # Permite llenar sin conexión, quedan guardados
                "533d44e4-eb83-4fa0-8372-faade0351a01", # Estado Pendiente de envío
                "e25349c9-e9ec-40b0-b3b2-e1f8dfc80920", # Sincroniza al recuperar señal, a más tardar al final del turno
            }
        },
        # Caso 5: Sección 5 del manual (Generación del reporte)
        {
            "pregunta": "¿Desde qué dispositivo se puede generar el reporte PDF?",
            "ids_relevantes": {
                "6bf4a599-ecd1-493d-bfb8-6bd4e35e14fb", # Solo desde computador, no celular ni tablet
            }
        },
        # Caso 6: Sección 3 del manual (Fotografías)
        {
            "pregunta": "¿Cuántas fotografías exige como mínimo cada formulario?",
            "ids_relevantes": {
                "66cce2da-5cf0-4b4b-a01f-0f6031fada49", # Dos fotos: antes y después
            }
        },
        # Caso 7: Sección 2 del manual (Turnos)
        {
            "pregunta": "¿Qué días abarcan los turnos de trabajo?",
            "ids_relevantes": {
                "4fa31dcd-74fc-4778-820b-80ce7d618bc2", # Dos turnos de jueves a miércoles
            }
        },
        # Caso 8: Sección 5 del manual (Revisión de la oficina)
        {
            "pregunta": "¿Qué hace la oficina si encuentra un error en un formulario?",
            "ids_relevantes": {
                "1dd7dcef-962d-4bdf-810d-6bc48703b912", # Lo devuelve al jefe de grupo indicando el campo
            }
        },
        # Caso 9: Sección 4 del manual (Riesgo de perder información)
        {
            "pregunta": "¿Qué riesgo hay en desinstalar la aplicación con formularios pendientes?",
            "ids_relevantes": {
                "c2bc3fde-4ee7-4a04-b42c-564fb4af970b", # Se pierde la información no sincronizada
            }
        },
        # Caso 10: Sección 6 del manual (Reporte dañado)
        {
            "pregunta": "¿Qué hacer si el reporte descargado aparece dañado o con celdas vacías?",
            "ids_relevantes": {
                "2eef596b-8094-4c10-a0b7-1ef4da36425e", # Problema de plantilla: reportar al soporte
            }
        },
        # Caso 11: Sección 6 del manual (Cómo reportar incidencias)
        {
            "pregunta": "¿Cómo se reporta una incidencia al soporte del sistema?",
            "ids_relevantes": {
                "04667e09-faf3-42a5-bb48-744bde1fd122", # Por el grupo de coordinación, con formulario, turno y captura
            }
        },
        # Caso 12: Secciones 2 y 5 del manual (Cierre de la orden de trabajo en SAP)
        {
            "pregunta": "¿Quién sube el reporte a SAP para cerrar la orden de trabajo?",
            "ids_relevantes": {
                "9228961d-4576-4dfc-925f-afeb396b33de", # Oficina o digitador carga en SAP
                "86669799-c8c3-4bf5-adbd-24cd7eb184ea", # El digitador sube documento y fotos a SAP
            }
        },
        # Caso 13: Pregunta sin respuesta en el manual (recall n/a)
        {
            "pregunta": "¿Cuánto cuesta la licencia de Eskuad?",
            "ids_relevantes": set()
        },
    ]

    resultados = evaluar_recuperacion(retriever, casos_evaluacion, 3)
    print(resultados)

    guardar_reporte("resultados_evaluacion_rag.txt", resultados, 3)

    """
    Precisión: Fórmula: Verdaderos Positivos / (Verdaderos Positivos + Falsos Positivos) 

    Exhaustividad (recall ) :
    Fórmula: Verdaderos Positivos / (Verdaderos Positivos + Falsos Negativos)
    """