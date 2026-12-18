from itertools import product

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from academico.demo_matematica import OPCIONES
from historial.demostracion import datos_curso, decimal_opcional
from historial.models import Alumno, ContextoEstudio, EvaluacionContenido, RegistroAnual, UnidadEducativa


class Command(BaseCommand):
    help = 'Prepara un colegio y tres cursos ficticios con notas, historial y diagnóstico.'

    def add_arguments(self, parser):
        parser.add_argument('--incluir-b', action='store_true', help='Incluye los tres paralelos B ficticios.')

    @transaction.atomic
    def handle(self, *args, **options):
        if not getattr(settings, 'MODO_DEMOSTRACION', False):
            raise CommandError('Utiliza --settings=config.demo_settings para preparar los datos ficticios.')
        colegio, _ = UnidadEducativa.objects.get_or_create(
            codigo='DEMO-INTEGRADA', defaults={'nombre': 'Unidad educativa de demostración', 'es_demostracion': True},
        )
        if not colegio.es_demostracion:
            raise CommandError('El código DEMO-INTEGRADA ya pertenece a un colegio sin marca de demostración.')
        from cuentas.services import nueva_cuenta
        from django.contrib.auth import get_user_model
        if colegio.anio_creacion is None:
            colegio.anio_creacion = 2002
        if not get_user_model().objects.filter(unidad=colegio, perfil='DIRECTOR', is_active=True).exists():
            nueva_cuenta(colegio, 'DIRECTOR', nombres='Dirección de demostración')
        colegio.operativa = True
        colegio.save(update_fields=['anio_creacion', 'operativa'])
        creados = 0
        paralelos = ('A', 'B') if options['incluir_b'] else ('A',)
        for grado, paralelo_actual in product((4, 5, 6), paralelos):
            datos = datos_curso(grado, paralelo_actual)
            registros = {}
            for fila in datos['actuales'] + datos['historia']:
                codigo, anio, grado_fila, paralelo, situacion, t1, t2, t3, anual, procedencia, observacion = fila
                alumno, _ = Alumno.objects.get_or_create(colegio=colegio, codigo=codigo)
                registro, nuevo = RegistroAnual.objects.get_or_create(
                    alumno=alumno, gestion=anio, defaults={
                        'grado': grado_fila, 'paralelo': paralelo, 'situacion': situacion,
                        't1': decimal_opcional(t1), 't2': decimal_opcional(t2),
                        't3': decimal_opcional(t3), 'anual': decimal_opcional(anual),
                        'procedencia': procedencia, 'observacion': observacion,
                        'archivo_origen': f'Curso_{grado}{paralelo_actual}_2026_FICTICIO.xlsx',
                    },
                )
                creados += nuevo
                if anio == 2026:
                    registros[codigo] = registro
            for codigo, contenido, puntaje, maximo, observacion in datos['diagnosticos']:
                if puntaje is not None:
                    EvaluacionContenido.objects.get_or_create(
                        registro=registros[codigo], contenido=contenido,
                        defaults={'obtenido': puntaje, 'maximo': maximo, 'observacion': observacion},
                    )
            for codigo, *respuestas in datos['encuestas']:
                ContextoEstudio.objects.get_or_create(registro=registros[codigo], defaults=dict(zip(OPCIONES, respuestas)))
        self.stdout.write(self.style.SUCCESS(
            f'Demostración preparada. {creados} registros anuales nuevos. '
            f'Grupos ficticios de cuarto, quinto y sexto {", ".join(paralelos)} de 2026.'
        ))
