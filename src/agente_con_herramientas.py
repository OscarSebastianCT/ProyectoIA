from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.tools import tool #herramientas
from langchain_classic.agents import (AgentExecutor, create_tool_calling_agent)

from langchain_core.prompts import (ChatPromptTemplate, MessagesPlaceholder)
#ChatPromptTemplate= me permite agregar system_instruccitions y user (human)

load_dotenv ()

modelo = ChatGoogleGenerativeAI(model="gemini-3.6-flash")

#Tool/ Herramienta es una funcion comun de python. Descripccion en lenguaje natural sera lo que el modelo lea (promt) para decidir si elige o no esta herramienta

@tool
def buscar_en_documentacion(consulta:str)-> str:
    """ Buscar informacion relevante de la documentacion interna del producto. 
    usar cuando la pregunta es sobre como funciona algo del sistema """

    documentacion = {
        "reintentos":"el cliente reintenta hasta 3 veces ante un TimeoutError, con espera creciente",
        "costos": "el costo se calcula a partir de totalTokenCount, segun la tarifa vigente"
}

    for clave, texto in documentacion.items():#recorre el diccionario 
        if clave in consulta.lower ():#si la clave esta en la consulta
            return texto # devuelve el texto

    return "No se encontro informacion relevante en la documentacion interna"

@tool
def calcular(expresion: str) -> str:

    """ evaluar una expresion aritmetica simple, como "350 + 250"
    usar cuando la pregunta requiere un calculo numerico
    """

    permitido = set("0123456789+-*/().")
    if not set(expresion) <= permitido: #si la expresion no esta permitida
        return "Expresion no permitida."
    try: #evalua la expresion
        return str(eval(expresion)) #evalua la expresion y devuelve el resultado 
    except Exception as e: #si ocurre un error 
        return f"Error al evaluar la expresion: {e}"

herramientas = [buscar_en_documentacion, calcular] #lista de herramientas

#plantilla, con system_instructions
prompt_agente =ChatPromptTemplate.from_messages([
    ("system", "eres un assitente que responde preguntas usando las herramientas disponibles cuando las necesites."),
    ("human", "{entrada}"),
    MessagesPlaceholder("agent_scratchpad") #el espacio donde Langchain va anotando, pasos/ciclos razonar-acturar-observar, que herramitas llamo y que devolvio
])

#Agente: modelo,herramientas,promt, formato
agente =create_tool_calling_agent(modelo, herramientas, prompt_agente)

#Orquetados: es el controla el ciclo razonar-acturar-observar
ejecuto_agente = AgentExecutor(
    agent=agente,
    tools=herramientas,
    verbose= True,#imprime los pasos que va siguiendo 
)

resultado = ejecuto_agente.invoke(
    {"entrada": "¿cuanto es 350+215?"}
)
print("respuesta Final:", resultado["output"])