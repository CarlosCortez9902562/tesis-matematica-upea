from django.conf import settings

from scripts.modelo_anual_demo import RUTA_MODELO, cargar_modelo, predecir_demo
from .contenidos import contenidos_grado
from .prediccion_institucional import cargar_institucional


def modelo_para(colegio, gestion=None, grado=None, paralelo=None):
    if colegio.es_demostracion and getattr(settings, 'MODO_DEMOSTRACION', False):
        return cargar_modelo(getattr(settings, 'MODELO_ANUAL_DEMO_RUTA', RUTA_MODELO))
    return cargar_institucional(colegio, gestion, grado, paralelo)


def simulador_para(colegio):
    """La simulación en fichas reales solo está disponible en la demo local."""
    if not colegio.es_demostracion and getattr(settings, 'MODO_DEMOSTRACION', False):
        return cargar_modelo(getattr(settings, 'MODELO_ANUAL_DEMO_RUTA', RUTA_MODELO))
    return None


def porcentaje_simulado(simulador, t1):
    if simulador is not None and t1 is not None:
        return predecir_demo(simulador, float(t1))['probabilidad'] * 100
    return None


def diagnostico_registro(registro):
    evaluaciones = {e.contenido: e for e in registro.evaluaciones.all()}
    resultados = []
    for contenido in contenidos_grado(registro.grado):
        evaluacion = evaluaciones.get(contenido['codigo'])
        item = {**contenido, 'evaluacion': evaluacion, 'estado': 'pendiente', 'porcentaje': 0}
        if evaluacion:
            item['porcentaje'] = float(evaluacion.obtenido / evaluacion.maximo * 100)
            item['estado'] = 'fortaleza' if evaluacion.obtenido == evaluacion.maximo else 'reforzar'
        resultados.append(item)
    return resultados


def fila_tablero(registro, historia, modelo):
    diagnostico = diagnostico_registro(registro)
    resultado = None
    if modelo is not None and registro.t1 is not None:
        resultado = predecir_demo(modelo, float(registro.t1))
    estado = 'pendiente'
    etiqueta = 'Sin T1' if registro.t1 is None else 'Validación pendiente'
    if resultado:
        estado = 'alerta' if resultado['alcanza_corte'] else 'sin_alerta'
        etiqueta = 'Con alerta' if resultado['alcanza_corte'] else 'Bajo el corte de alerta'
    return {
        'registro': registro, 'historia': historia,
        'anios': sum(any(getattr(h, c) is not None for c in ('t1', 't2', 't3', 'anual')) for h in historia),
        'modelo_ficticio': modelo['datos_ficticios'] if modelo else None,
        'corte_modelo': modelo['corte_alerta'] * 100 if modelo else None,
        'riesgo': resultado['probabilidad'] * 100 if resultado else None,
        'estado': estado, 'etiqueta': etiqueta, 'diagnostico': diagnostico,
        'evaluados': sum(item['evaluacion'] is not None for item in diagnostico),
        'fortalezas': [item for item in diagnostico if item['estado'] == 'fortaleza'],
        'refuerzos': [item for item in diagnostico if item['estado'] == 'reforzar'],
    }
