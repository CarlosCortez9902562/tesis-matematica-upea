"""Disponibilidad y lectura de modelos anuales evaluados por unidad."""
import json
import math
from pathlib import Path

from django.conf import settings
from django.db.models import Count, Q

from .models import RegistroAnual


def cobertura_anual(unidad, antes_de):
    pares = RegistroAnual.objects.filter(
        alumno__colegio=unidad, gestion__lt=antes_de,
        grado__range=(4, 6), paralelo__in=('A', 'B'),
        t1__isnull=False, anual__isnull=False,
    ).exclude(situacion='RETIRADO')
    return pares.aggregate(total=Count('pk'), bajos=Count('pk', filter=Q(anual__lt=51)))


def directorio_modelos():
    return Path(settings.BASE_DIR) / 'modelos_institucionales'


def cargar_institucional(unidad, gestion, grado, paralelo):
    if gestion is None or grado not in (4, 5, 6) or paralelo not in ('A', 'B'):
        return None
    ruta = directorio_modelos() / f'unidad_{unidad.pk}.json'
    try:
        with ruta.open(encoding='utf-8') as archivo:
            datos = json.load(archivo)
        if (datos['version'] != 1 or datos['unidad'] != unidad.codigo
                or datos['datos_ficticios'] is not False or datos['entradas'] != ['T1']
                or datos['umbral_anual'] != 51 or gestion <= datos['gestion_evaluacion']):
            return None
        if any(datos['particiones'][grupo][clase] < 1 for grupo in ('ajuste', 'prueba')
               for clase in ('bajos', 'suficientes')):
            return None
        modelo = datos['modelo']
        if any(len(modelo[campo]) != 1 for campo in ('medias', 'escalas', 'pesos')):
            return None
        valores = [datos['corte_alerta'], modelo['intercepto'], modelo['medias'][0],
                   modelo['escalas'][0], modelo['pesos'][0]]
        if not all(type(x) in (int, float) and math.isfinite(x) for x in valores):
            return None
        if not 0 < datos['corte_alerta'] < 1 or modelo['escalas'][0] <= 0:
            return None
        return datos
    except (OSError, KeyError, ValueError, TypeError, OverflowError):
        return None
