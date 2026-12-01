"""
Pruebas de los 4 criterios no compensables del Gate 2.
Usan embeddings y un modelo de mentira, asi no gastan tokens ni necesitan la llave.

Correr desde la carpeta del proyecto:  python -m pytest tests/test_gate2.py -v
"""
import json
import sys
from pathlib import Path

import pytest
from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_core.messages import AIMessage
from langgraph.types import Command

sys.path.insert(0, "src")  #mis archivos de src se importan entre ellos sin "src."
import rag_indexer
import registro_rag
import grafo_supervision


class ModeloFalso:
    #reemplaza a Gemini: responde siempre lo mismo y con cita
    def __init__(self, model):
        pass

    def invoke(self, mensajes):
        return AIMessage(content="Cada formulario exige dos fotografias [1].",
                         usage_metadata={"input_tokens": 270, "output_tokens": 12, "total_tokens": 282})


@pytest.fixture
def indice(tmp_path, monkeypatch):
    #indice en una carpeta temporal con embeddings de mentira
    monkeypatch.setattr(rag_indexer, "GoogleGenerativeAIEmbeddings", lambda model: DeterministicFakeEmbedding(size=768))
    monkeypatch.setattr(registro_rag, "ChatGoogleGenerativeAI", ModeloFalso)
    vs, _ = rag_indexer.cargar_o_indexar(persist_directory=str(tmp_path / "vs"))
    return vs


#1.- el pipeline corre de punta a punta
def test_pipeline_corre_de_punta_a_punta(indice, tmp_path):
    _, estado = rag_indexer.cargar_o_indexar(persist_directory=str(tmp_path / "vs"))
    assert estado == "indice_reutilizado"  #la segunda vez no se reconstruye
    registro = registro_rag.registrar_consulta(indice, "¿Cuántas fotos exige cada formulario?")
    assert registro["tokens"]["input_tokens"] == 270
    assert registro["version_prompt"]


#2.- cada respuesta cita su fuente
def test_respuestas_citan_fuente(indice):
    registro = registro_rag.registrar_consulta(indice, "¿Cuántas fotos exige cada formulario?")
    assert registro["citas_disponibles"]
    for cita in registro["citas_disponibles"].values():
        assert cita.startswith("manual_eskuad.txt - ")  #archivo + seccion del manual


#3.- los logs no guardan el texto de la pregunta ni de la respuesta
def test_logs_sin_contenido_crudo(indice):
    pregunta = "¿Qué pasa con los formularios que se llenan sin señal?"
    registro = registro_rag.registrar_consulta(indice, pregunta)
    assert pregunta not in json.dumps(registro, ensure_ascii=False)
    assert "dos fotografias" not in json.dumps(registro, ensure_ascii=False)

    logs = Path("rag_logs.jsonl").read_text(encoding="utf-8").splitlines()
    de_esta_consulta = [json.loads(l) for l in logs if registro["trace_id"] in l]
    assert len(de_esta_consulta) >= 3  #consulta_recibida, documentos_recuperados, consumo_llm
    for linea in de_esta_consulta:
        assert pregunta not in json.dumps(linea, ensure_ascii=False)


#4.- la supervision humana funciona de verdad
def test_supervision_humana_funciona(tmp_path, monkeypatch):
    monkeypatch.setattr(grafo_supervision, "ARCHIVO_ACTIVO", tmp_path / "prompt_activo.json")
    app = grafo_supervision.app_despliegue

    #se detiene antes de activar
    config = {"configurable": {"thread_id": "test-1"}}
    pausado = app.invoke({"huella_nueva": "abc123", "aprobado": False}, config=config)
    assert "__interrupt__" in pausado
    assert not (tmp_path / "prompt_activo.json").exists()

    #si rechazo, no se activa
    rechazo = app.invoke(Command(resume=False), config=config)
    assert rechazo["aprobado"] is False
    assert not (tmp_path / "prompt_activo.json").exists()

    #si apruebo (en otro hilo), se guarda como activa
    config2 = {"configurable": {"thread_id": "test-2"}}
    app.invoke({"huella_nueva": "abc123", "aprobado": False}, config=config2)
    app.invoke(Command(resume=True), config=config2)
    assert json.loads((tmp_path / "prompt_activo.json").read_text())["huella"] == "abc123"


def test_rag_no_corre_sin_prompt_aprobado(indice, monkeypatch):
    monkeypatch.setattr(registro_rag, "obtener_activa", lambda: None)
    with pytest.raises(SystemExit):
        registro_rag.registrar_consulta(indice, "¿Cuántas fotos?")