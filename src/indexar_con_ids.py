import os

from dotenv import load_dotenv
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_chroma import Chroma
from langchain_core.documents import Document

load_dotenv()

ARCHIVO_CORPUS = "manual_de_usuario.txt"
CARPETA_DB = "vectorstore"
CHUNK_SIZE = 200
CHUNK_OVERLAP = 30

# Muestra desde dónde se está ejecutando, para no crear carpetas en otro lado
print("Carpeta actual:", os.getcwd())
if not os.path.exists(ARCHIVO_CORPUS):
    raise SystemExit(f"No encuentro '{ARCHIVO_CORPUS}': ejecuta este script desde la raíz del proyecto.")

# 1. Leer el corpus
with open(ARCHIVO_CORPUS, "r", encoding="utf-8") as f:
    contenido = f.read()

documentos = [Document(page_content=contenido, metadata={"fuente": ARCHIVO_CORPUS})]

# 2. Dividir en chunks
splitter = RecursiveCharacterTextSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)
chunks = splitter.split_documents(documentos)

# 3. Revisar que no haya chunks vacíos antes de gastar tokens
vacios = [i for i, c in enumerate(chunks) if not c.page_content.strip()]
if vacios:
    raise SystemExit(f"Chunks vacíos en las posiciones {vacios}: revisa el corpus.")

# 4. Ids explícitos y predecibles: doc0, doc1, doc2...
ids = [f"doc{i}" for i in range(len(chunks))]

# 5. Indexar (si lo vuelves a correr, los mismos ids se actualizan en vez de duplicarse)
embeddings = GoogleGenerativeAIEmbeddings(model="models/gemini-embedding-001")
vectorstore = Chroma.from_documents(
    documents=chunks,
    embedding=embeddings,
    ids=ids,
    persist_directory=CARPETA_DB,
)

# 6. Mostrar el inventario para etiquetar las preguntas del Bloque 27
print(f"\nIndexados {vectorstore._collection.count()} chunks en '{CARPETA_DB}'\n")
datos = vectorstore.get()
for chunk_id, texto in sorted(zip(datos["ids"], datos["documents"]), key=lambda x: int(x[0][3:])):
    print(f"[{chunk_id}] {texto.replace(chr(10), ' ')}\n")