from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


class MigracionDatosV3Tests(TransactionTestCase):
    def test_registros_existentes_conservan_identidad_notas_y_origen(self):
        ejecutor = MigrationExecutor(connection)
        antiguos = [('historial', '0002_unidadeducativa_es_demostracion_contextoestudio_and_more'), ('cuentas', '0001_initial')]
        ejecutor.migrate(antiguos)
        apps = ejecutor.loader.project_state(antiguos).apps
        Unidad = apps.get_model('historial', 'UnidadEducativa')
        Alumno = apps.get_model('historial', 'Alumno')
        Registro = apps.get_model('historial', 'RegistroAnual')
        unidad = Unidad.objects.create(codigo='LEGADO-UNO', nombre='Unidad anterior')
        otra = Unidad.objects.create(codigo='LEGADO-DOS', nombre='Otra unidad anterior')
        alumno = Alumno.objects.create(colegio=unidad, codigo='MISMO-CODIGO')
        distinto = Alumno.objects.create(colegio=otra, codigo='MISMO-CODIGO')
        registro = Registro.objects.create(alumno=alumno, gestion=2025, grado=4, paralelo='A', situacion='CONTINUA', t1=0, anual=50, archivo_origen='archivo-original.xlsx')
        ejecutor = MigrationExecutor(connection)
        ejecutor.migrate(ejecutor.loader.graph.leaf_nodes())
        from historial.models import RegistroAnual, UnidadEducativa
        actual = RegistroAnual.objects.get(pk=registro.pk)
        self.assertEqual(actual.alumno_id, alumno.pk)
        self.assertNotEqual(actual.alumno_id, distinto.pk)
        self.assertEqual(actual.t1, 0)
        self.assertEqual(actual.anual, 50)
        self.assertEqual(actual.archivo_origen, 'archivo-original.xlsx')
        self.assertEqual(actual.curso_unidad.unidad_id, unidad.pk)
        self.assertEqual(actual.curso_unidad.gestion.anio, 2025)
        self.assertIsNone(UnidadEducativa.objects.get(pk=unidad.pk).anio_creacion)

    def tearDown(self):
        ejecutor = MigrationExecutor(connection)
        ejecutor.migrate(ejecutor.loader.graph.leaf_nodes())
        super().tearDown()
