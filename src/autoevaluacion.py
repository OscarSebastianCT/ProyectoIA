#Autoevaluacion del Gate 2 antes de entregar (funcion de la primera leccion de la unidad)

def promedio_ponderado(puntajes, pesos):
    return sum(puntajes[d] * pesos[d] for d in pesos)


pesos = {
    "pipeline_funcional": 0.25, "recuperacion_citacion": 0.15,
    "costo_latencia": 0.10, "personalizacion": 0.15,
    "observabilidad": 0.15, "seguridad_gobernanza": 0.20,
}

mi_puntaje = {
    "pipeline_funcional": 90,     #indexa, reutiliza el indice y responde de punta a punta; probado en mi pc
    "recuperacion_citacion": 75,  #P=0,42 y R=0,85 en 13 preguntas; citas con seccion, pero hay chunks cortados
    "costo_latencia": 85,         #corrida real con tokens, costo y tiempo por consulta en el README
    "personalizacion": 85,        #corri el metodo del bloque 30 con mis datos, gano RAG sin empate
    "observabilidad": 85,         #logs json con trace_id por etapa y sin texto crudo
    "seguridad_gobernanza": 80,   #filtro, versiones, supervision y matriz; el excel de prueba aun tiene nombres reales
}

no_compensables = {
    "pipeline_corre_de_punta_a_punta": True,  #python src/registro_rag.py sin errores
    "respuestas_citan_fuente": True,          #citas con archivo y seccion del manual
    "logs_sin_contenido_crudo": True,         #revisado con Select-String y con tests/test_gate2.py
    "supervision_humana_funciona": True,      #grafo_supervision.py pausa, aprueba y rechaza
}

promedio = promedio_ponderado(mi_puntaje, pesos)
todos_los_no_compensables_ok = all(no_compensables.values())
print(f"promedio: {promedio:.1f}, no compensables OK? {todos_los_no_compensables_ok}")