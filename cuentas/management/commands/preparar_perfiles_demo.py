from io import StringIO

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from academico.models import Curso, GestionAcademica
from cuentas.services import nueva_cuenta, prefijo
from historial.models import AsignacionDocente, CursoUnidad, UnidadEducativa


class Command(BaseCommand):
    help = 'Prepara perfiles ficticios por unidad y cursos A/B de primero a sexto.'

    @transaction.atomic
    def handle(self, *args, **options):
        if not getattr(settings, 'MODO_DEMOSTRACION', False):
            raise CommandError('Utiliza config.demo_settings para los perfiles ficticios.')
        from historial.models import BajaUnidad
        if BajaUnidad.objects.filter(codigo='DEMO-INTEGRADA').exists():
            self.stdout.write('Se respeta la baja de la unidad de demostración.')
            return
        call_command('preparar_demo_integrada', incluir_b=True, stdout=StringIO())
        unidad = UnidadEducativa.objects.select_for_update().get(codigo='DEMO-INTEGRADA')
        gestion = GestionAcademica.objects.get(anio=2026)
        for paralelo in ('A', 'B'):
            docente = get_user_model().objects.filter(unidad=unidad, codigo=f'DEMO-DOC-{paralelo}').first()
            if docente is None:
                docente, _ = nueva_cuenta(unidad, 'DOCENTE', codigo=f'DEMO-DOC-{paralelo}', nombres=f'Docente ficticio {paralelo}')
            for grado in range(1, 7):
                curso, _ = Curso.objects.get_or_create(grado=grado, paralelo=paralelo)
                oferta, _ = CursoUnidad.objects.get_or_create(unidad=unidad, gestion=gestion, curso=curso,
                    defaults={'codigo': f'{prefijo(unidad)}{grado}{paralelo}'})
                AsignacionDocente.objects.get_or_create(docente=docente, curso=oferta)
        for alumno in unidad.alumnos.all():
            if not get_user_model().objects.filter(alumno=alumno).exists():
                nueva_cuenta(unidad, 'ESTUDIANTE', codigo=alumno.codigo, alumno=alumno, nombres=f'Estudiante ficticio {alumno.codigo}')
        self.stdout.write(self.style.SUCCESS(
            'Perfiles de demostración preparados. En Cuentas, el administrador puede restablecer '
            'una clave individual para probar el acceso de director, docente o estudiante.'
        ))
