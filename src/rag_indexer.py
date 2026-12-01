import hashlib #para sacar la huella del manual
from dotenv import load_dotenv #importa variables de entorno
from langchain_text_splitters import RecursiveCharacterTextSplitter #función para dividir (chunking)
from langchain_google_genai import GoogleGenerativeAIEmbeddings #embedding de Gemini
from langchain_chroma import Chroma #Chroma = vector store
from langchain_core.documents import Document

load_dotenv()
"""
Auditar localmente que no haya chunks vacíos ni duplicados antes de gastar tokens en embeddings
"""
def verificar_integridad(chunks, corpus_original):
    #Recorrer todos los chunks con su indice (i), quitamos espacios/saltos de línea
    #guardo lista de posiciones de cualquier fragmento que haya quedado en blanco
    vacios = [i for i, c in enumerate(chunks) if not c.page_content.strip()]

    #Extraigo el texto plano de cada objeto, lista
    textos = [c.page_content for c in chunks]

    #lista1 = ["manzana", "pera", "manzana", "uvas"]
    #set1 = ["manzana", "pera", "uvas"]

    #Set/Conjunto es una lista de valores únicos
    #Convierto la lista de textos en un set (para eliminar repetidos automáticamente), y si la longitud es distinta a la original significa que tenemos chunks iguales
    hay_duplicados = len(textos) != len(set(textos))

    if vacios:
        raise ValueError(f"Se detectaron chunks vacíos en los índices: {vacios}")
    if hay_duplicados:
        print("Advertencia: Se detectaron chunks duplicados en el corpus.")

    #Sumar el otal de caracteres de todos los chunks generados vs. el total de caracteres del corpus original
    total_chars_chunks = sum(len(c.page_content) for c in chunks)
    total_chars_corpus = sum(len(d) for d in corpus_original)

    print(f"Integridad OK | Chunks: {len(chunks)} | Caracteres (corpus/chunks): {total_chars_corpus}/{total_chars_chunks}")

"""
Recibir un corpus/texto dividirlo, calcular el embedding, y guardar el corpus en mi vector store
"""
def indexar_corpus(corpus, persist_directory, chunk_size=200, chunk_overlap=30, es_documento=False):
    #Dividir en fragmentos más pequeños corpus/texto
    splitter = RecursiveCharacterTextSplitter( #Configuración para la división
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap
    )

    #División
    #chunks = splitter.create_documents(texts=corpus, metadatas=[{"origen": "manual.pdf", "pagina": 2}])
    if not es_documento:
        chunks = splitter.create_documents(corpus) #create_documents: me permite agregar metadatos
    else:
        chunks = splitter.split_documents(corpus)

    #Todo: generar ids y mandarlos

    #verificar_integridad(chunks, corpus)

    #Embedding
    embeddings = GoogleGenerativeAIEmbeddings(model="models/gemini-embedding-001")

    #Si esta función recibe ids, actualizar los ids que ya existían y generar un nuevo chunk para aquellos que no
    #Si no envío ids, se generan de manera automática
    vector_store = Chroma.from_documents(
        documents=chunks,
        embedding=embeddings,
        persist_directory=persist_directory
        #ids=["id1", "id2"]
    )

    return vector_store

"""
Función que abre/carga la carpeta existente del disco para leerla. NO GASTO TOKENS
"""
def cargar_vectorstore(persist_directory):
    embeddings = GoogleGenerativeAIEmbeddings(model="models/gemini-embedding-001")
    return Chroma(persist_directory=persist_directory, embedding_function=embeddings)

def eliminar_por_ids(vectorstore, ids_a_borrar):
    vectorstore.delete(ids=ids_a_borrar)

def agregar_documentos(vectorstore, nuevos_textos, prefijo_id, chunk_size=200, chunk_overlap=30):
    #doc_
    splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    nuevo_chunks = splitter.create_documents(nuevos_textos) #Lista de los fragmentos

    #Crear los ids
    ids_nuevos = [f"{prefijo_id}_{i}" for i in range(len(nuevo_chunks))] #["doc_0", "doc_1", "doc_2"]

    #ids_nuevos = []
    #for i in range(len(nuevo_chunks)):
    #   ids_nuevos.append(f"{prefijo_id}_{i}"")

    verificar_integridad(nuevo_chunks, nuevos_textos)

    try:
        vectorstore.add_documents(ids=ids_nuevos, documents=nuevo_chunks)
        #vectorstore.add_documents(nuevo_chunks, ids_nuevos)
        print(f"Agregados {len(nuevo_chunks)} chunks con el prefijo {prefijo_id}")
    except Exception as error:
        print("Error al agregrar nuevos documentos: ", error)

"""
Realiza la búsqueda semántica (por significado, NO POR PALABRA EXACTA) en el vector store.
Devuelve una lista con los resultados semejantes
"""
def buscar_similares(vectorstore, pregunta, k=3):
    #El modelo (Gemini) se encarga únicamente de hacer la traducción de la pregunta a vectores numéricos (gasta tokens)
    #Chroma se encarga de regresarme la lista con los chunks más parecidos
    #Chroma mide la distancia Euclidiana (L2). Entre más bajo sea el número, más cercano es el significado.
    resultados = vectorstore.similarity_search_with_score( #with_score regresa también la distancia euclidiana
        query=pregunta, #Gastamos tokens en traducir la pregunta a vectores numéricos
        k=k #La cantidad de chunks que quiero que regrese
    )

    #resultados = [ {"page_content": "CONTENIDO DEL CHUNK", "metadata": {"fuente": "documento.pdf"}}, {}, {} ]

    #iterar para imprimir todos los resultados
    for i, (doc, score)in enumerate(resultados, start=1):
        print(f"[Resultado {i}] Distancia (score): {score:.4f}")
        print(f"Contenido: {doc.page_content}")
        if doc.metadata:
            print(f"Metadata: {doc.metadata}")

    return resultados

def formatear_contexto(chunks_recuperados):
    lineas = []
    citas = {}

    """
    chunks_recuperados = [

        {
            "page_content": "Cada formulario exige como mínimo dos fotografías",
            "metadata": {
                "fuente": "manual_eskuad.txt",
                "fecha": "2026-11-13"
            }
        },
        {},
        {}
    
    ]
    """

    for i, doc in enumerate(chunks_recuperados, start=1):
        #Si el chunk no se indexó con metadata["fuente"], devolverá "desconocida"
        fuente = doc.metadata.get("fuente", "desconocida") #"manual_eskuad.txt"
        lineas.append(f"[{i}] {doc.page_content}") # [1] "Cada formulario exige como mínimo dos fotografías"
        seccion = doc.metadata.get("seccion") #para que la cita diga tambien la seccion del manual
        citas[i] = f"{fuente} - {seccion}" if seccion else fuente #{1: "manual_eskuad.txt - 4. Trabajo sin Señal..."}

    contexto = "\n\n".join(lineas)
    return contexto, citas

#¿Cuál es el ID de cada chunk?
def inspeccionar_chunks(vectorstore):
    datos = vectorstore.get()
    #datos["ids"], datos["documents"], datos["metadatas"]
    total = len(datos["ids"])
    print(f"-- INVENTARIO DE CHUNKS EN CHROMA (Total: {total}) --")

    """
    [
        (manual_eskuad_000, Este manual describe el uso de los formularios digitales de terreno..., {"fuente": "manual_eskuad.txt", ...}),
        (manual_eskuad_001, El sistema cubre siete formularios: Pauta de Ejecución de Soldaduras..., {"fuente": "manual_eskuad.txt", ...}),
    ]

    chunk_id = manual_eskuad_000
    texto = Este manual describe el uso de los formularios digitales de terreno...
    meta = {"fuente": "manual_eskuad.txt", "seccion": "1. Propósito y Alcance del Sistema", "huella": "..."}
    """
    for i, (chunk_id, texto, meta) in enumerate(zip(datos["ids"], datos["documents"], datos["metadatas"]), start=1):
        print(f"[{i}] ID: {chunk_id}")
        print(f"Fuente/Meta: {meta}")
        resumen = texto.replace("\n", " ") #Quita los saltos de línea y obten solo los primeros 100 caracteres
        print(f"Contenido: {resumen}...")

#Indice que se crea una vez y despues se reutiliza
CARPETA_INDICE = "vectorstore"   #no se sube a git, se crea al correr
CORPUS = "manual_eskuad.txt"

def cargar_o_indexar(persist_directory=CARPETA_INDICE, ruta=CORPUS):
    #la primera vez indexa, despues reutiliza. si el manual cambio lo vuelve a indexar
    embeddings = GoogleGenerativeAIEmbeddings(model="models/gemini-embedding-001")
    vs = Chroma(collection_name="manual_eskuad", embedding_function=embeddings,
                persist_directory=persist_directory)

    texto = open(ruta, encoding="utf-8").read()
    huella = hashlib.sha256(texto.encode()).hexdigest()[:12]  #si cambio el manual cambia la huella
    guardado = vs.get()

    if guardado["ids"] and guardado["metadatas"][0].get("huella") == huella:
        print(f"indice_reutilizado | chunks: {len(guardado['ids'])}")
        return vs, "indice_reutilizado"

    estado = "indice_actualizado" if guardado["ids"] else "indice_creado"
    if guardado["ids"]:
        vs.delete(ids=guardado["ids"])  #borro lo viejo para que no se dupliquen

    #separo el manual por seccion (las lineas con ##) para que cada chunk
    #guarde de que seccion viene
    secciones = []
    for bloque in texto.split("\n## ")[1:]:
        titulo, _, contenido = bloque.partition("\n")
        secciones.append(Document(page_content=contenido.strip(),
                                  metadata={"fuente": ruta, "seccion": titulo.strip(), "huella": huella}))

    chunks = RecursiveCharacterTextSplitter(chunk_size=200, chunk_overlap=30).split_documents(secciones)
    verificar_integridad(chunks, [d.page_content for d in secciones])  #reviso que no hayan chunks vacios
    ids = [f"manual_eskuad_{i:03d}" for i in range(len(chunks))]  #ids fijos, no cambian aunque reindexe
    vs.add_documents(documents=chunks, ids=ids)
    print(f"{estado} | chunks: {len(chunks)}")
    return vs, estado


if __name__ == "__main__":
    #Constante
    CARPETA_DB = "vectorstore_ejemplo"

    # corpus = [
    #     "El jefe de grupo completa el formulario en terreno desde una tablet o celular.",
    #     "La oficina revisa el formulario, descarga el PDF y carga la información en SAP.",
    #     "Cada formulario exige como mínimo dos fotografías: antes y después.",
    # ]

    # #indexar_corpus(corpus, CARPETA_DB) #Almacenar el texto
    # #indexar_corpus(corpus=corpus, persist_directory=CARPETA_DB, chunk_size=250, chunk_overlap=35)

    # vs = cargar_vectorstore(CARPETA_DB) #Cargar la carpeta para poder consultarla/actualizarla más adelante
    # print("Chunks indexados: ", vs._collection.count()) #Imprime los chunks indexados

    # datos = vs.get()
    # print("IDs almacenados: ", datos["ids"])
    # print("Chunks almacenados: ", datos["documents"])

    # #eliminar_por_ids(["579517b3-b962-4d38-aaae-def944b4e486"])

    # nueva_politica = ["Los formularios pendientes deben sincronizarse antes del final del turno"]
    # #agregar_documentos(vs, nueva_politica, "doc_nuevo", 150, 20)
    # agregar_documentos(
    #     vectorstore=vs, 
    #     nuevos_textos=nueva_politica, 
    #     prefijo_id="doc_nuevo", 
    #     chunk_size=150, 
    #     chunk_overlap=20
    # )

    # datos = vs.get()
    # print("IDs almacenados: ", datos["ids"])
    # print("Chunks almacenados: ", datos["documents"])

    vs, estado = cargar_o_indexar()  #antes: cargar_vectorstore(CARPETA_DB)
    # pregunta = "¿Qué pasa si lleno un formulario sin señal?"
    
    # chunks_recuperados = buscar_similares(vs, pregunta, k=2)

    # #k = Cantidad de chunks que quiero que regrese
    # retrievier = vs.as_retriever(search_kwargs={"k": 2}) #Adapta lo que tenía en Chroma para poder utilizarlo en LangChain
    # #Ventaja principal: Cadena o Agente | 
    # resultados = retrievier.invoke("¿Quién carga la información en SAP?")
    # for r in resultados:
    #     print(r.page_content)

    #Instalación adicional si queremos leer pdf, docs, etc
    with open("manual_eskuad.txt", "r", encoding="utf-8") as f: #r: read, a: append, w: write
        contenido = f.read()

    documentos = [Document(page_content=contenido, metadata={"fuente": "manual_eskuad.txt", "fecha": "2026-11-13"})]

    #indexar_corpus(documentos, CARPETA_DB, es_documento=True) #comentado para que no vuelvan a ingresar el manual de usuario en su vs

    datos = vs.get()
    print("IDs almacenados: ", datos["ids"])
    print("Chunks almacenados: ", datos["documents"])

    retriever = vs.as_retriever(search_kwargs={"k": 2})
    # chunks_recuperados = retriever.invoke("¿Cuántas fotos exige cada formulario?")

    # contexto, citas = formatear_contexto(chunks_recuperados)
    # print("--CONTEXTO FORMATEADO--")
    # print(contexto)
    # print("--DICCIONARIO DE CITAS--")
    # print(citas)

    inspeccionar_chunks(vs)

    #consulta: "¿Qué hago si el reporte descargado aparece dañado?"
    #ids_relevantes = {"manual_eskuad_023"}

    #*****ADVERTENCIA***** Código para borrar todo mi vectorstore
    # if os.path.exists(CARPETA_DB):
    #     shutil.rmtree(CARPETA_DB)