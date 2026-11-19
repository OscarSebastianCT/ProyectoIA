from unittest.mock import MagicMock

from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from src.enrutamiento import (
    construir_paso_clasificacion,
    construir_cadena_con_enrutamiento,
    construir_cadena_queja_segura,
    procesar_mensaje_seguro,
)

#Mensajes de prueba basados en consultas a un registro de trabajos de mantenimiento


def test_clasificacion_normaliza_antes_de_comparar():
    modelo_falso = MagicMock()
    modelo_falso.return_value = AIMessage(content=" Pregunta \n")

    resultado = construir_paso_clasificacion(modelo_falso).invoke(
        {"mensaje": "¿Cuántos trabajos hay registrados este mes?"}
    )

    assert resultado == "pregunta"


def test_enrutamiento_va_a_cadena_queja():
    clasificacion_falsa = MagicMock()
    clasificacion_falsa.return_value = "queja"
    cadena_queja_falsa = MagicMock()
    cadena_queja_falsa.return_value = "respuesta de queja"

    cadena = construir_cadena_con_enrutamiento(
        paso_clasificacion=clasificacion_falsa,
        cadena_queja=cadena_queja_falsa,
    )
    resultado = cadena.invoke(
        {"mensaje": "El reporte muestra más trabajos de los que hay en el registro"}
    )

    assert cadena_queja_falsa.called
    assert resultado == "respuesta de queja"


def test_enrutamiento_va_a_cadena_sugerencia():
    clasificacion_falsa = MagicMock()
    clasificacion_falsa.return_value = "sugerencia"
    cadena_sugerencia_falsa = MagicMock()
    cadena_sugerencia_falsa.return_value = "respuesta de sugerencia"

    cadena = construir_cadena_con_enrutamiento(
        paso_clasificacion=clasificacion_falsa,
        cadena_sugerencia=cadena_sugerencia_falsa,
    )
    resultado = cadena.invoke(
        {"mensaje": "Sería útil poder filtrar los trabajos por cuadrilla"}
    )

    assert cadena_sugerencia_falsa.called
    assert resultado == "respuesta de sugerencia"


def test_enrutamiento_va_a_cadena_pregunta():
    clasificacion_falsa = MagicMock()
    clasificacion_falsa.return_value = "pregunta"
    cadena_pregunta_falsa = MagicMock()
    cadena_pregunta_falsa.return_value = "respuesta de pregunta"

    cadena = construir_cadena_con_enrutamiento(
        paso_clasificacion=clasificacion_falsa,
        cadena_pregunta=cadena_pregunta_falsa,
    )
    resultado = cadena.invoke(
        {"mensaje": "¿Cuántos trabajos hizo la cuadrilla de soldadura?"}
    )

    assert cadena_pregunta_falsa.called
    assert resultado == "respuesta de pregunta"


def test_enrutamiento_usa_default_ante_categoria_desconocida():
    clasificacion_falsa = MagicMock()
    clasificacion_falsa.return_value = "categoria_inventada"
    cadena_pregunta_falsa = MagicMock()
    cadena_pregunta_falsa.return_value = "respuesta por defecto"

    cadena = construir_cadena_con_enrutamiento(
        paso_clasificacion=clasificacion_falsa,
        cadena_pregunta=cadena_pregunta_falsa,
    )
    resultado = cadena.invoke(
        {"mensaje": "¿Cuántos trabajos hay en ese sector?"} #Ambigua: no dice qué sector
    )

    assert cadena_pregunta_falsa.called
    assert resultado == "respuesta por defecto"


def test_cadena_queja_usa_fallback_ante_fallo_del_modelo():
    def fallar_a_proposito(x):
        raise ConnectionError("simulado")
    cadena_queja_falsa = RunnableLambda(fallar_a_proposito)
    cadena_queja_segura = construir_cadena_queja_segura(
        cadena_queja_falsa
    )

    resultado = cadena_queja_segura.invoke(
        {"mensaje": "Los números del reporte no cuadran"}
    )

    assert "equipo" in resultado.lower()


def test_procesar_mensaje_seguro_devuelve_respuesta_normal():
    clasificacion_falsa = MagicMock()
    clasificacion_falsa.return_value = "pregunta"
    cadena_pregunta_falsa = MagicMock()
    cadena_pregunta_falsa.return_value = "respuesta de pregunta"

    cadena_falsa = construir_cadena_con_enrutamiento(
        paso_clasificacion=clasificacion_falsa,
        cadena_pregunta=cadena_pregunta_falsa,
    )

    resultado = procesar_mensaje_seguro(
        cadena_falsa, "¿Cuántos trabajos quedan pendientes?"
    )

    assert resultado == "respuesta de pregunta"


def test_procesar_mensaje_seguro_no_propaga_excepciones(caplog):
    clasificacion_falsa = MagicMock()
    clasificacion_falsa.side_effect = ConnectionError(
        "simulado"
    )

    cadena_falsa = construir_cadena_con_enrutamiento(
        paso_clasificacion=clasificacion_falsa,
    )

    resultado = procesar_mensaje_seguro(
        cadena_falsa, "¿Cuántos trabajos se cerraron esta semana?"
    )

    assert "no pudimos procesar" in resultado.lower()
    assert "Error procesando mensaje" in caplog.text #El error queda en el log