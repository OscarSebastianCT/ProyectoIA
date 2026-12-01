#Herramientas Personalizadas
#Intro a Memoria
from dotenv import load_dotenv
from langchain_core.tools import tool #nos permite generar las herramientas para el agente
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder #las plantillas y anota el ciclo
from langchain_core.runnables import RunnableLambda #permite ejecutar funciones juntar
from langchain_google_genai import ChatGoogleGenerativeAI #nos permite utilizar o crear el modelo
from langchain_classic.agents import (
    AgentExecutor, #uno nos ayuda a crear el agente y la otra orquesta
    create_tool_calling_agent,
)
from pydantic import BaseModel, Field, ValidationError #campo que estamos creando
from langchain_core.chat_history import InMemoryChatMessageHistory #Crear el historial en base a la sesión
from langchain_core.runnables.history import RunnableWithMessageHistory #Encapsular mi agente para que implemente la memoria

import queue
import threading
import sys
from datetime import datetime, timezone
import json
import pandas as pd #para contar los registros del Excel
from pathlib import Path #para ubicar la carpeta data
import hashlib #para la huella de los textos en las trazas

#=== Configuraciones e Inicializaciones===
load_dotenv()
modelo = ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite")

#=== Persistencia y Análisis de Trazabilidad ===
def generar_huella(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:12]

def registrar_traza(session_id: str, entrada: str, resultado: dict) -> None:
    """resultado = {"intermediate_steps": [
        {
        "AgentAction": {
                "tool": x,
                "tool_input": argumentos   
            },
        "str_observation": respuesta de la herramienta
        },
    ]}
    """
    registro = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "session_id": session_id,
        #no guardo textos con nombres de trabajadores, solo largos y huellas
        "entrada_len": len(entrada),
        "entrada_hash": generar_huella(entrada),
        "acciones": [
            {
                "herramienta": accion.tool,
                "argumentos": list(accion.tool_input) if isinstance(accion.tool_input, dict) else [], #solo los nombres, no los valores
                "observacion_len": len(str(observacion))
            }
            for accion, observacion in resultado.get("intermediate_steps", [])
        ],
        "respuesta_final_len": len(resultado.get("output", ""))
    }

    with open("trazas_agente.jsonl", "a", encoding="utf-8") as archivo:
        archivo.write(json.dumps(registro, ensure_ascii=False) + "\n")

#=== Auditoría/Human in the Loop ===
registro_aprobaciones = []

def esperar_aprobacion(mensaje: str, tiempo_limite_segundos: int = 15) -> bool:
    cola_respuesta = queue.Queue() #primero que entrada primero que sale, cola=queue

    def pedir_entrada():
        try:
            texto = input(mensaje) #voy a tener una entrafa con el mensaje
            cola_respuesta.put(texto.strip().lower())# voy a tener una respuesta, strip es para quitar los espacios del inicio
        except(EOFError, KeyboardInterrupt):         #lower minusculas, put ingresar
            cola_respuesta.put("") #si no tengo una respuesta lo dejo vacio
    
    hilo = threading.Thread(target=pedir_entrada, daemon=True) #delego la funcion a alguien especifico
    hilo.start()

    try:
        respuesta = cola_respuesta.get(timeout=tiempo_limite_segundos)
        return respuesta == "s"
    except queue.Empty:
        print("Tiempo de espera agotado. Solicitud denegada por timeout")
        return False

def registrar_aprobacion(herramienta: str, argumentos: dict, aprobado: bool) -> None:
    registro_aprobaciones.append({
        "herramienta": herramienta,
        "argumentos": argumentos,
        "aprobado": aprobado,
        "fecha_hora": datetime.now().isoformat() #2026-11-10T15:56:10
    })


#=== Esquemas de Validación ===
class ArgumentosConsultaEnvio(BaseModel): #class ClaseHija(ClasePadre):, es el que nos permite la personalizacion 
    """
    Esquema para documentar y validar argumentos campo por campo ante el LLM.
    """
    numero_seguimiento: str = Field( #fiel nos dice los detalles que va a tener mi argumento
        description="Número de seguimiento del envío, por ejemplo 'AR129012'."
    )
    incluir_historial: bool = Field(
        default= False, #default sirve para poner un valor por defecto
        description="Si es True, incluye en historial completo de los estados, no solo el actual."
    )

#=== Base de Datos ===
ESTADOS = {
    "AR12345": {
        "actual": "En tránsito, entrega estimada de 2 días",
        "direccion": "Av. Grecia 1200, Antofagasta",
        "historial": [
            "Recibido en depósito",
            "En tránsito"
        ]
    },
    "AR12346": {
        "actual": "Entregado",
        "direccion": "Calle Sotomayor 450, Calama",
        "historial": [
            "Recibido en depósito",
            "En tránsito"
        ]
    }
}

#=== Herramientas ===
#@tool("nuevo_nombre")
@tool(args_schema=ArgumentosConsultaEnvio) #LangChain transforma esta clase en un esquema JSON que se envía al LLM. El modelo lo lee textualmente
def consultar_estado_envio_detallado(numero_seguimiento: str, incluir_historial: bool = False):
    """
    Consulta el estado de un envío, con la opción de incluir el historial completo.
    """
    envio = ESTADOS.get(numero_seguimiento) #AR12346
    #envio = {
    #     "actual": "Entregado",
    #     "historial": [
    #         "Recibido en depósito",
    #         "En tránsito"
    #     ]
    # }
    if envio is None:
        return f"No se encontró un envío con el número {numero_seguimiento}."
    
    #Si no se solicita el historial, retornamos solo el estado actual
    if not incluir_historial:
        return envio["actual"]

    #Si sí se solicita el historial, formatear y retornar la info
    historial = ", ".join(envio["historial"]) # "Recibido en depósito, En tránsito"
    return f"{envio['actual']} (historial: {historial})" #"Entregado" (historial: Recibido en depósito, En tránsito)

@tool
def calcular_costo_envio(peso_kg: float, distancia_km: float) -> str:
    """Calcula el costo estimado de un envío según su peso y la distancia a recorrer.
    Usar cuando el usuario pregunta cuánto va a costar enviar algo."""
    costo = 500 + (peso_kg * 120) + (distancia_km * 3)
    return f"El costo estimado es de ${costo:.2f}"

#MODIFICACIÓN: herramienta nueva de riesgo medio (escritura reversible)
@tool
def cambiar_direccion_entrega(numero_seguimiento: str, nueva_direccion: str) -> str:
    """
    Cambia la dirección de entrega de un envío que todavía no fue entregado.
    Usar solo cuando el usuario pide explícitamente cambiar la dirección de entrega.
    Es reversible: se guarda la dirección anterior.
    """
    envio = ESTADOS.get(numero_seguimiento)
    if envio is None:
        return f"No se encontró un envío con el número {numero_seguimiento}."

    if envio["actual"] == "Entregado":
        return f"El envío {numero_seguimiento} ya fue entregado; no se puede cambiar la dirección."

    direccion_anterior = envio["direccion"]
    envio["direccion_anterior"] = direccion_anterior #permite revertir el cambio
    envio["direccion"] = nueva_direccion
    return f"Dirección del envío {numero_seguimiento} cambiada de '{direccion_anterior}' a '{nueva_direccion}'."

MONTO_MAXIMO_REEMBOLSO = 75000

@tool
def generar_reembolso(numero_pedido: str, monto: float) -> str:
    """
    Generar un reembolso económico para un pedido. Acción irreversible: requiere aprobación humana antes de ejecutarse.
    """
    #MODIFICACIÓN: validar el monto antes de molestar al supervisor
    if monto <= 0:
        return "Monto inválido: el reembolso debe ser mayor a 0."
    if monto > MONTO_MAXIMO_REEMBOLSO:
        return f"El monto ${monto} supera el máximo permitido (${MONTO_MAXIMO_REEMBOLSO}). Debe gestionarse manualmente."

    mensaje = f"[SUPERVISIÓN HUMANA REQUERIDA] El usuario solicita reembolsar ${monto} para el pedido {numero_pedido}. ¿Desea aprobar? (s/n): "

    #Congelar el proceso, hasta que el supervisor de el visto bueno
    aprobado = esperar_aprobacion(mensaje, tiempo_limite_segundos=15)

    #Registrar en la lista si se aprobó o rechazó el reembolso
    registrar_aprobacion(
        herramienta="generar_reembolso",
        argumentos={"numero_pedido": numero_pedido, "monto": monto},
        aprobado=aprobado
    )

    if not aprobado:
        return "Reembolso no aprobado por el supervisor o cancelado por timeout"
    
    #Acciones para regresar el dinero (Ej: llamada a la pasarela de pago)
    return f"Reembolso de {monto} fue generado con éxito para el pedido {numero_pedido}"

#=== Herramientas para el Excel de mantenimiento de vía ===
#Las herramientas de envíos de arriba quedan definidas, pero el agente ya no las usa.
#La idea es la de mi decisión de arquitectura: el modelo solo elige los filtros y pandas cuenta.

CARPETA_DATA = Path(__file__).resolve().parent.parent / "data"
RUTA_EXCEL = CARPETA_DATA / "registros_prueba.xlsx"
CARPETA_REPORTES = CARPETA_DATA / "reportes"

df_registros = pd.read_excel(RUTA_EXCEL)

#Nombres cortos para que el modelo no tenga que escribir los nombres largos de las columnas
COLUMNAS = {
    "orden": "Orden de trabajo",
    "persona": "Personal que Ejecuta la Pauta/ Colaborador EPS",
    "cuadrilla": "Cuadrilla",
    "ramal": "Ramal",
}

def filtrar_registros(persona: str = "", cuadrilla: str = "", ramal: str = "") -> pd.DataFrame:
    """Filtra el Excel. Busca el texto dentro de la celda, sin importar mayúsculas,
    para que 'Principal Baja' encuentre 'RPPAL-BAJA( Principal Baja )'."""
    resultado = df_registros
    for columna, valor in [("persona", persona), ("cuadrilla", cuadrilla), ("ramal", ramal)]:
        if valor:
            coincide = resultado[COLUMNAS[columna]].astype(str).str.contains(valor, case=False, regex=False, na=False)
            resultado = resultado[coincide]
    return resultado

class ArgumentosFiltro(BaseModel):
    persona: str = Field(default="", description="Nombre o parte del nombre del trabajador, por ejemplo 'Julio Varela'. Vacío si no se filtra por persona.")
    cuadrilla: str = Field(default="", description="Nombre o parte del nombre de la cuadrilla, por ejemplo 'Intermedia Baja D1'. Vacío si no se filtra por cuadrilla.")
    ramal: str = Field(default="", description="Código o nombre del ramal, por ejemplo 'RPPAL-BAJA' o 'Pampa'. Vacío si no se filtra por ramal.")

@tool(args_schema=ArgumentosFiltro)
def contar_registros(persona: str = "", cuadrilla: str = "", ramal: str = "") -> str:
    """
    Cuenta los registros de mantenimiento de vía que cumplen los filtros (persona, cuadrilla y/o ramal).
    Usar SIEMPRE que pregunten cuántos trabajos o registros hay; nunca contar a mano.
    """
    resultado = filtrar_registros(persona, cuadrilla, ramal)
    ordenes = resultado[COLUMNAS["orden"]].nunique()
    return f"{len(resultado)} registros ({ordenes} órdenes de trabajo distintas) con filtros persona='{persona}', cuadrilla='{cuadrilla}', ramal='{ramal}'."

@tool
def listar_valores(columna: str) -> str:
    """
    Muestra los valores que existen en una columna ('persona', 'cuadrilla' o 'ramal') y cuántos registros tiene cada uno.
    Usar cuando la pregunta es ambigua (por ejemplo 'Pampa' es ramal y también cuadrilla) o para saber qué opciones hay.
    """
    if columna not in ("persona", "cuadrilla", "ramal"):
        return "Columna no válida. Usa 'persona', 'cuadrilla' o 'ramal'."
    conteo = df_registros[COLUMNAS[columna]].value_counts()
    return "; ".join(f"{valor}: {cantidad}" for valor, cantidad in conteo.items())

@tool(args_schema=ArgumentosFiltro)
def exportar_reporte(persona: str = "", cuadrilla: str = "", ramal: str = "") -> str:
    """
    Guarda en un Excel nuevo (carpeta data/reportes) los registros que cumplen los filtros.
    Usar solo cuando el usuario pide exportar o generar un reporte. Es reversible: basta con borrar el archivo.
    """
    resultado = filtrar_registros(persona, cuadrilla, ramal)
    if resultado.empty:
        return "No hay registros con esos filtros; no se generó ningún reporte."

    CARPETA_REPORTES.mkdir(parents=True, exist_ok=True)
    #El nombre lleva fecha y hora para no sobrescribir nunca un reporte anterior
    nombre = f"reporte_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    resultado.to_excel(CARPETA_REPORTES / nombre, index=False)
    return f"Reporte '{nombre}' guardado con {len(resultado)} registros."

@tool
def enviar_reporte_gerencia(nombre_archivo: str, mensaje: str) -> str:
    """
    Envía a gerencia un reporte ya generado con exportar_reporte, junto con un mensaje.
    Acción irreversible: una vez enviado no se puede retirar. Requiere aprobación humana.
    """
    #Límite: solo se pueden enviar reportes que salieron de exportar_reporte (el número lo calculó pandas, no el modelo)
    ruta = CARPETA_REPORTES / Path(nombre_archivo).name
    if not ruta.exists():
        return f"El reporte '{nombre_archivo}' no existe en data/reportes. Primero hay que generarlo con exportar_reporte."

    registros = len(pd.read_excel(ruta))
    texto = f"[SUPERVISIÓN HUMANA REQUERIDA] Enviar a gerencia '{ruta.name}' ({registros} registros) con el mensaje: '{mensaje}'. ¿Desea aprobar? (s/n): "
    aprobado = esperar_aprobacion(texto, tiempo_limite_segundos=15)

    registrar_aprobacion(
        herramienta="enviar_reporte_gerencia",
        argumentos={"nombre_archivo": ruta.name, "mensaje": mensaje},
        aprobado=aprobado
    )

    if not aprobado:
        return "Envío no aprobado por el supervisor o cancelado por timeout. El reporte no se envió."

    #Simulado: aquí iría el envío real por correo
    print(f"(simulado) Correo enviado a gerencia con {ruta.name}")
    return f"Reporte '{ruta.name}' enviado a gerencia."

#Listado de herramientas
#herramientas = [consultar_estado_envio_detallado, calcular_costo_envio, cambiar_direccion_entrega, generar_reembolso] #versión envíos
herramientas = [contar_registros, listar_valores, exportar_reporte, enviar_reporte_gerencia]

#=== Gestión de historial en memoria ===
historiales = {}
"""
historiales = {
    'cliente_123': {MENSAJES},
    'cliente_345': {MENSAJES},
    'cliente_567': {"Cuánto me cuesta x y y?"}
}
"""
def obtener_historial(session_id: str): #cliente_567
    if session_id not in historiales:
        historiales[session_id] = InMemoryChatMessageHistory()
    return historiales[session_id]


#=== Construcción del agente ===
prompt_agente = ChatPromptTemplate.from_messages([
    # (
    #     "system", "Eres un asistente de logística que responde preguntas usando las herramientas disponibles."
    # ),
    (
        "system", "Eres un asistente para la gerencia y jefaturas de una constructora. Respondes preguntas sobre los registros de mantenimiento de vía usando SOLO las herramientas disponibles. Nunca inventes ni calcules números tú mismo: usa contar_registros. Si una palabra puede ser ramal, cuadrilla o persona, usa listar_valores o pregunta. Basa tu respuesta solo en lo que devuelven las herramientas."
    ),
    MessagesPlaceholder("chat_history"), #messaesplaaceholder es el espacio donde va anotando
    ("human", "{entrada}"),
    MessagesPlaceholder("agent_scratchpad") #el espacio donde langchain va anotando, pasos/ciclos razonar-actuar-observar, que herramientas llamo y devolvieron
])

agente = create_tool_calling_agent(modelo, herramientas, prompt_agente)

ejecutor_agente = AgentExecutor(
    agent=agente,
    tools=herramientas,
    verbose=True, #muestra en la terminal lo que va pensando
    return_intermediate_steps=True
)

#**kwargs
limpiar_salida = RunnableLambda(
    lambda d: {**d, "output": d["output"][0]["text"] if isinstance(d.get("output"), list) else d.get("output")}
)

cadena_agente = ejecutor_agente | limpiar_salida

#agente con memoria
agente_con_memoria = RunnableWithMessageHistory(
    cadena_agente,
    obtener_historial,
    input_messages_key="entrada",
    history_messages_key="chat_history",
    output_messages_key="output"
)

#=== Ejecución ===
if __name__ == "__main__":
    # resultado = ejecutor_agente.invoke(
    #     {"entrada": "¿Cuál es el estado del envío AR12345, con su historial?"}
    # )

    #print("Respuesta: ", resultado["output"][0]["text"])
    
    # config1 = {"configurable": {"session_id": "cliente_456"}}
    # resultado1 = agente_con_memoria.invoke(
    #     {"entrada": "¿Cuál es el estado del envío AR12345, con su historial?"},
    #     config1
    # )

    # print("Turno 1: ", resultado1["output"])

    # resultado2 = agente_con_memoria.invoke(
    #     {"entrada": "¿Y ese mismo envío ya fue entregado?"},
    #     config1
    # )

    # print("Turno 2: ", resultado2["output"])

    # config2 = {"configurable": {"session_id": "cliente_567"}}
    # resultado3 = agente_con_memoria.invoke(
    #     {"entrada": "¿Cuánto cuesta enviar un paquete de 3kg a 300km"},
    #     config2
    # )

    # print("Turno 3:", resultado3['output'])

    # resultado4 = agente_con_memoria.invoke(
    #     {"entrada": "¿Y cuánto costaría con el doble de peso?"},
    #     config2
    # )

    # print("Turno 4:", resultado4['output'])

    # config_reembolso = {"configurable": {"session_id": "cliente_123"}}
    # resultado_reembolso = agente_con_memoria.invoke(
    #     {"entrada": "Mi pedido PED123 llegó roto. Exijo un reembolso de mis 25000 pesos."},
    #     config_reembolso
    # )

    # print("Resultado: ", resultado_reembolso)

    # print("Registros de reembolsos:")
    # for registro in registro_aprobaciones:
    #     print(registro)

    #MODIFICACIÓN: una entrada por cada herramienta (riesgo bajo, medio y alto), todas con traza
    # pruebas = [
    #     ("cliente_246", "¿Cuánto me cuesta enviar un paquete de 2.5kg a 50km?"),
    #     ("cliente_456", "¿Cuál es el estado del envío AR12345, con su historial?"),
    #     ("cliente_789", "Quiero cambiar la dirección de entrega del envío AR12345 a Av. Angamos 0610, Antofagasta"),
    #     ("cliente_123", "Mi pedido PED123 llegó roto. Exijo un reembolso de mis 25000 pesos."),
    # ]

    #una prueba por herramienta. Las dos últimas usan la misma sesión para que la memoria recuerde el reporte
    pruebas = [
        ("jefatura_01", "¿Cuántos registros tiene Julio Varela?"),
        ("jefatura_02", "¿Qué ramales hay en los registros y cuántos trabajos tiene cada uno?"),
        ("gerencia_01", "Exporta un reporte con los trabajos de Julio Varela en el ramal RPAMPA"),
        ("gerencia_01", "Envía ese reporte a gerencia con el mensaje 'Trabajos de Julio Varela en Pampa'"),
    ]

    for session_id, entrada in pruebas:
        config = {"configurable": {"session_id": session_id}}
        #si la API falla (503 o 429), avisa y sigue con la siguiente prueba en vez de caerse
        try:
            resultado = agente_con_memoria.invoke({"entrada": entrada}, config)
        except Exception as error:
            print(f"No se pudo responder '{entrada}' porque falló la API: {error}")
            continue
        print("Respuesta:", resultado["output"])
        registrar_traza(session_id=session_id, entrada=entrada, resultado=resultado)

    print("Registros de aprobaciones:")
    for registro in registro_aprobaciones:
        print(registro)