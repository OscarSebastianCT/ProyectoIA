#Bloque 30: decision de personalizacion para mi asistente del manual de Eskuad

def recomendar_estrategia(respuestas):
    puntos = {"RAG": 0, "Fine-tuning completo": 0, "PEFT": 0}

    if respuestas["informacion_cambia_seguido"]:
        puntos["RAG"] += 3
    if respuestas["problema_de_formato_o_tono"]:
        puntos["PEFT"] += 2
        puntos["Fine-tuning completo"] += 1
    if respuestas["dataset_grande_y_de_calidad"]:
        puntos["Fine-tuning completo"] += 2
        puntos["PEFT"] += 1
    if respuestas["presupuesto_limitado_o_iterar_rapido"]:
        puntos["RAG"] += 2
        puntos["PEFT"] += 1
    if respuestas["necesita_multiples_variantes"]:
        puntos["PEFT"] += 2

    maximo = max(puntos.values())
    ganadoras = [tecnica for tecnica, p in puntos.items() if p == maximo]
    return puntos, ganadoras


respuestas_mi_caso = {
    "informacion_cambia_seguido": True,             #el manual y los excel de la obra cambian cada semana o mes
    "problema_de_formato_o_tono": False,            #revise las 4 respuestas de registro_latencia_costo_rag.jsonl y las 4 citan con [n]
    "dataset_grande_y_de_calidad": False,           #solo tengo 13 preguntas de evaluacion, no 200 ejemplos
    "presupuesto_limitado_o_iterar_rapido": True,   #no tengo gpu ni presupuesto, puedo pagar 0 entrenamientos
    "necesita_multiples_variantes": False,          #un solo asistente para oficina y gerencia
}

if any(valor is None for valor in respuestas_mi_caso.values()):
    raise SystemExit("Completa las cinco respuestas con True o False antes de continuar.")

puntos, ganadoras = recomendar_estrategia(respuestas_mi_caso)
print(puntos)
print("candidatas:", ganadoras)

#prueba: cambio la respuesta que mas dudas me dio (formato) para ver que pasa
otra = dict(respuestas_mi_caso, problema_de_formato_o_tono=True)
print("si tuviera problema de formato:", recomendar_estrategia(otra))


def generar_esqueleto_decision(problema, puntos, ganadoras):
    empate = len(ganadoras) > 1
    lineas = []
    lineas.append("# Decision de personalizacion")
    lineas.append("")
    lineas.append("## 1. El problema")
    lineas.append(problema)
    lineas.append("")
    lineas.append("## 2. Resultado del metodo de decision")
    for tecnica, p in sorted(puntos.items(), key=lambda x: -x[1]):
        lineas.append(f"- {tecnica}: {p} puntos")
    if empate:
        lineas.append("")
        lineas.append(f"**Empate entre: {', '.join(ganadoras)}**")
    lineas.append("")
    lineas.append("## 3. Tecnica elegida y por que")
    if empate:
        lineas.append(
            "[COMPLETAR: el puntaje no resolvio el empate solo -- "
            "justifica aqui con criterio propio]"
        )
    else:
        lineas.append(f"[COMPLETAR: por que {ganadoras[0]} responde mejor a este caso]")
    lineas.append("")
    lineas.append("## 4. Que necesitarias para ejecutarla")
    lineas.append(
        "[COMPLETAR: corpus faltante, o cantidad de ejemplos etiquetados que faltan]"
    )
    return "\n".join(lineas)


esqueleto = generar_esqueleto_decision(
    "La oficina y la gerencia necesitan consultar el manual de formularios de Eskuad y otros "
    "documentos de la obra que cambian cada semana o mes, y cada respuesta tiene que decir de "
    "donde sale, gastando lo menos posible.",
    puntos,
    ganadoras,
)
print(esqueleto)

with open("decision_personalizacion.md", "w", encoding="utf-8") as f:
    f.write(esqueleto)