"""Incorpora T1 de quinto y sexto A usando el ZIP de notas ya entregado."""
from zipfile import BadZipFile, ZipFile

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from historial.importacion import confirmar, previsualizar
from historial.models import UnidadEducativa


class Command(BaseCommand):
    help = 'Revisa los T1 de 5.º A y 6.º A de NSDLP (2026). Añade --aplicar para guardar.'

    def add_arguments(self, parser):
        parser.add_argument('zip')
        parser.add_argument('--aplicar', action='store_true')

    @transaction.atomic
    def handle(self, zip, aplicar, **options):
        try:
            unidad = UnidadEducativa.objects.get(codigo='NSDLP', es_demostracion=False)
            with ZipFile(zip) as paquete:
                for grado in (5, 6):
                    nombre = f'Curso_{grado}A_2026.xlsx'
                    miembro = paquete.getinfo(f'Notas/{nombre}')
                    if miembro.file_size > 5 * 1024**2:
                        raise CommandError('La planilla excede el tamaño admitido.')
                    archivo = SimpleUploadedFile(nombre, paquete.read(miembro))
                    previa = previsualizar(archivo, unidad, 2026, grado, 'A')
                    actuales = [f for f in previa['filas'] if f['gestion'] == 2026]
                    if previa['incidencias'] or not actuales:
                        raise CommandError(f'{grado}.º A tiene incidencias. Revisa la planilla en el sistema.')
                    for fila in actuales:
                        datos, anterior = fila['datos'], fila['anterior']
                        if datos['t1'] is None or any(datos[c] != (anterior or {}).get(c) for c in ('t2', 't3', 'anual')):
                            raise CommandError(f'{grado}.º A debe incorporar exclusivamente notas de T1.')
                        if anterior:
                            fila['datos'] = {**anterior, 't1': datos['t1']}
                    # Los antecedentes ya están en la base. Este comando completa solo 2026.
                    previa['filas'] = actuales
                    previa['diagnosticos'] = []
                    previa['encuestas'] = []
                    self.stdout.write(f'{grado}.º A: {len(actuales)} notas de T1 válidas.')
                    if aplicar:
                        self.stdout.write(str(confirmar(previa)))
        except (OSError, KeyError, BadZipFile, ValidationError, UnidadEducativa.DoesNotExist) as error:
            raise CommandError('No se pudo leer el paquete de notas compatible para NSDLP.') from error
        self.stdout.write('Notas guardadas.' if aplicar else 'Vista previa. Usa --aplicar para guardar.')
