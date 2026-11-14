from dotenv import load_dotenv
import os
from langchain_google_genai import ChatGoogleGenerativeAI # nos permite utilizar o crear el modelo
from langchain_core.prompts import PromptTemplate # importa la clase para crear la plantilla
from langchain_core.output_parsers import StrOutputParser # parsea y transformar la respuesta en un string
from langchain_core.runnables import (RunnableBranch, RunnablePassthrough) #bifurcaciones/brancher/ramificaciones

load_dotenv()

modelo = ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite")

plantilla_clasificacion = PromptTemplate.from_template(

    "clasifica el siguiente mensaje en una sola palabra: "
    "pregunta, queja o segerencia. responder solo con esa palabra \n\n{mensaje}"

)


paso_clasificacion =(
    plantilla_clasificacion
    | modelo
    | StrOutputParser()
    | (lambda texto: texto.strip().lower())
)

""" mensaje_prueba = "mi telefono no esta funcionando"

clasificacion = paso_clasificacion.invoke(
    {"mensaje": mensaje_prueba}
)

print(clasificacion) """

cadena_pregunta = (
    PromptTemplate.from_template("responde esta pregunta tecnica con precision \n\n{mensaje}")
    | modelo
    | StrOutputParser()
        
    )

cadena_queja =(
    PromptTemplate.from_template("responde esta queja con empatia, reconociendo el problema antes de ofrecer una solucion \n\n{mensaje}")
    | modelo
    | StrOutputParser()
        
)

cadena_sugerencia =(
    PromptTemplate.from_template("Agradece esta sugerencia y explica como se evaluara dentro del producto: \n\n{mensaje}")
    | modelo
    | StrOutputParser()
        
)


""" caminos = RunnableBranch(
    (condicion_1, rama_1), #if
    (condicion_2, rama_2), #elif
    (condicion_3, rama_3), #elif
    (condicion_4, rama_4), #elif
    rama_por_defecto #else
)# cada condicion debe ser una funcion; suele ser un lambda
"""

#x = {"clasificacion": "queja", "mensaje": "mi telefono no funciona"} 
bifurcacion = RunnableBranch(
    (lambda x: x["clasificacion"] == "queja", cadena_queja), #if x ["clasificacion"] == "queja": cadena_queja   
    (lambda x: x["clasificacion"] == "sugerencia", cadena_sugerencia),# elif x ["clasificacion"] == "sugerencia": cadena_sugerencia 
    cadena_pregunta #else: cadena_pregunta
)

#cadena_con_enrutamiento, RunnablePassthrough()
cadena_con_enrutamiento = (
    #ejecuta paso_clasificacion, obtener la respuesta como clasificacion y tambien conservar el mensaje original
    RunnablePassthrough.assign(clasificacion=paso_clasificacion)
    | bifurcacion
)

resultado = cadena_con_enrutamiento.invoke(
    {"mensaje": "deberian de tener mas agentes disponibles"}
)

print(resultado)

#entrada inicial: ("mensaje": "deberian tener mas gente disponibles")
#
#
#RunnablePassthrough
#    1: pasa el mensaja a paso_clasificacion-> return "sugerencia"
#    2: fusiono clasificacion y mensaje 
#    3: return {"mensaje": "deberian de tener mas agentes disponibles", "clasificacion": "sugerencia"}
#
#
# bifurcacion (RunnableBranch)
#    ¿clasificacion == "queja"? NO
#    ¿clasificacion == "sugerencia"? SI
#        entra a la cadena de sugerencias
#        cadena_sugerencia.invoke
#        Return respuesta final generada






