from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from historial.models import UnidadEducativa
from django.db import transaction


class Command(BaseCommand):
    help = 'Crea un colegio ficticio sin estudiantes ni calificaciones.'

    @transaction.atomic
    def handle(self, *args, **options):
        if not getattr(settings, 'MODO_DEMOSTRACION', False):
            raise CommandError('Para preparar el colegio ficticio use --settings=config.demo_settings.')
        colegio, creado = UnidadEducativa.objects.get_or_create(
            codigo='FICT-COLEGIO', defaults={'nombre': 'Unidad educativa ficticia para pruebas'},
        )
        if creado:
            from cuentas.services import nueva_cuenta
            colegio.anio_creacion = 2002
            colegio.es_demostracion = True
            nueva_cuenta(colegio, 'DIRECTOR', nombres='Director ficticio')
            colegio.operativa = True
            colegio.save(update_fields=['anio_creacion', 'es_demostracion', 'operativa'])
        self.stdout.write(self.style.SUCCESS(
            f'{colegio}. {"Creado" if creado else "Ya existe"}. '
            'Abra /seguimiento/, descargue la plantilla y complete Notas. No se generaron notas.'
        ))
