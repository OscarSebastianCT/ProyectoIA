"""Bloque 32 - Paso 2: punto de supervisión humana para activar una versión nueva del prompt."""
import json
from datetime import datetime
from typing import TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import StateGraph, START, END
from langgraph.types import interrupt, Command

from registro_prompts import ARCHIVO_ACTIVO, obtener_activa


class EstadoDespliegue(TypedDict):
    huella_nueva: str
    aprobado: bool


def proponer(estado: EstadoDespliegue):
    return {}


def supervisar(estado: EstadoDespliegue):
    decision = interrupt({
        "motivo": "aprobar nueva version del prompt del RAG de Eskuad",
        "huella_propuesta": estado["huella_nueva"],
    })
    #Idea del profe: Command(resume="no") activaría la versión porque un texto no vacío es True
    if type(decision) is not bool:
        raise ValueError("La decisión tiene que ser True o False")
    return {"aprobado": decision}


def aplicar(estado: EstadoDespliegue):
    if estado["aprobado"]:
        print("version", estado["huella_nueva"], "activada")
        ARCHIVO_ACTIVO.parent.mkdir(exist_ok=True)
        ARCHIVO_ACTIVO.write_text(json.dumps({"huella": estado["huella_nueva"],
                                            "fecha": datetime.now().isoformat(timespec="seconds")}),
                                encoding="utf-8")
    else:
        print("version", estado["huella_nueva"], "rechazada, se mantiene la anterior")
    return {}


grafo = StateGraph(EstadoDespliegue)
grafo.add_node("proponer", proponer)
grafo.add_node("supervisar", supervisar)
grafo.add_node("aplicar", aplicar)
grafo.add_edge(START, "proponer")
grafo.add_edge("proponer", "supervisar")
grafo.add_edge("supervisar", "aplicar")
grafo.add_edge("aplicar", END)

app_despliegue = grafo.compile(checkpointer=InMemorySaver())

if __name__ == "__main__":
    from registro_prompts import registro
    huella = registro.ultima("prompt_rag_eskuad")["huella"]  #la versión con la regla anti-inyección

    #1) queda en pausa esperando aprobación
    config = {"configurable": {"thread_id": "eskuad-despliegue-1"}}
    resultado = app_despliegue.invoke({"huella_nueva": huella, "aprobado": False}, config=config)
    print("1) tras invocar:", resultado)
    print("2) pendiente:", app_despliegue.get_state(config).interrupts[0].value)

    #2) camino de aprobación
    resultado = app_despliegue.invoke(Command(resume=True), config=config)
    print("3) tras aprobar:", resultado)

    #3) camino de rechazo, con otro thread_id
    config2 = {"configurable": {"thread_id": "eskuad-despliegue-2"}}
    app_despliegue.invoke({"huella_nueva": huella, "aprobado": False}, config=config2)
    resultado = app_despliegue.invoke(Command(resume=False), config=config2)
    print("4) tras rechazar:", resultado)
    print("5) version activa guardada:", obtener_activa())  #sigue siendo la aprobada en el paso 3