"""Evalúa la misma regresión logística con los registros de la unidad."""
import json
import math

from django.core.management.base import BaseCommand, CommandError

from historial.models import RegistroAnual, UnidadEducativa
from historial.prediccion_institucional import directorio_modelos
from scripts.evaluar_matematica import ajustar_logistica, probabilidad_logistica


class Command(BaseCommand):
    help = 'Evalúa T1 frente al resultado anual de una unidad. La publicación requiere --publicar.'

    def add_arguments(self, parser):
        parser.add_argument('unidad')
        parser.add_argument('--entrenamiento', type=int, required=True)
        parser.add_argument('--evaluacion', type=int, required=True)
        parser.add_argument('--corte-alerta', type=float, required=True)
        parser.add_argument('--publicar', action='store_true')

    def handle(self, unidad, entrenamiento, evaluacion, corte_alerta, publicar, **options):
        if entrenamiento >= evaluacion or not math.isfinite(corte_alerta) or not 0 < corte_alerta < 1:
            raise CommandError('Indica dos gestiones en orden y un corte entre 0 y 1.')
        try:
            colegio = UnidadEducativa.objects.get(codigo=unidad, es_demostracion=False)
        except UnidadEducativa.DoesNotExist as error:
            raise CommandError('Unidad institucional no encontrada.') from error
        filas = RegistroAnual.objects.filter(
            alumno__colegio=colegio, gestion__in=(entrenamiento, evaluacion),
            grado__range=(4, 6), paralelo__in=('A', 'B'),
            t1__isnull=False, anual__isnull=False,
        ).exclude(situacion='RETIRADO').order_by('alumno_id')
        ajustar = [(r.alumno_id, float(r.t1), int(r.anual < 51)) for r in filas if r.gestion == entrenamiento]
        presentes = {r[0] for r in ajustar}
        prueba = [(r.alumno_id, float(r.t1), int(r.anual < 51)) for r in filas
                  if r.gestion == evaluacion and r.alumno_id not in presentes]
        particiones = {}
        for nombre, datos in [('ajuste', ajustar), ('prueba', prueba)]:
            bajos = sum(y for _, _, y in datos)
            particiones[nombre] = {'bajos': bajos, 'suficientes': len(datos) - bajos}
            self.stdout.write(f'{nombre}: {len(datos)} pares elegibles · {bajos} bajo 51.')
        if any(min(c.values()) == 0 for c in particiones.values()):
            raise CommandError('Ambas clases deben estar presentes en ajuste y prueba. Modelo sin publicar.')
        modelo = ajustar_logistica([(t,) for _, t, _ in ajustar], [y for _, _, y in ajustar])
        matriz = [[0, 0], [0, 0]]
        referencia = [[0, 0], [0, 0]]
        mayoritaria = int(particiones['ajuste']['bajos'] > particiones['ajuste']['suficientes'])
        for _, t, y in prueba:
            matriz[y][int(probabilidad_logistica(modelo, (t,)) >= corte_alerta)] += 1
            referencia[y][mayoritaria] += 1
        self.stdout.write(f'Matriz [[VN, FP], [FN, VP]] · logística {matriz} · referencia {referencia}')
        if publicar:
            ruta = directorio_modelos() / f'unidad_{colegio.pk}.json'
            ruta.parent.mkdir(parents=True, exist_ok=True)
            contenido = {
                'version': 1, 'unidad': colegio.codigo, 'datos_ficticios': False,
                'entradas': ['T1'], 'umbral_anual': 51, 'corte_alerta': corte_alerta,
                'gestion_entrenamiento': entrenamiento, 'gestion_evaluacion': evaluacion,
                'particiones': particiones, 'matriz': matriz, 'referencia': referencia, 'modelo': modelo,
            }
            try:
                with ruta.open('x', encoding='utf-8') as archivo:
                    json.dump(contenido, archivo, indent=2, allow_nan=False)
            except FileExistsError as error:
                raise CommandError('Ya existe un modelo. Respalda su archivo antes de reemplazarlo.') from error
            self.stdout.write(self.style.SUCCESS('Modelo disponible para gestiones posteriores a la prueba.'))
