from io import BytesIO, StringIO
from pathlib import Path

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from openpyxl import load_workbook

from .importacion import confirmar, entradas_t1, previsualizar
from .models import Alumno, ContextoEstudio, EvaluacionContenido, RegistroAnual, UnidadEducativa
from .presentacion import diagnostico_registro


@override_settings(MODO_DEMOSTRACION=True)
class IntegracionCursoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('preparar_demo_integrada', stdout=StringIO())
        cls.colegio = UnidadEducativa.objects.get(codigo='DEMO-INTEGRADA')
        cls.admin = get_user_model().objects.create_superuser('admin_integrado', '', 'clave-prueba')

    def setUp(self):
        self.client.force_login(self.admin)

    def archivo(self, grado=5, cambios=None):
        ruta = Path(__file__).parent / 'plantillas' / f'Curso_{grado}A_2026_FICTICIO.xlsx'
        contenido = ruta.read_bytes()
        if cambios:
            libro = load_workbook(BytesIO(contenido))
            for hoja, celdas in cambios.items():
                for celda, valor in celdas.items():
                    libro[hoja][celda] = valor
            salida = BytesIO()
            libro.save(salida)
            libro.close()
            contenido = salida.getvalue()
        return SimpleUploadedFile(ruta.name, contenido)

    def parametros(self, grado=5):
        return {'colegio': self.colegio.pk, 'gestion': 2026, 'grado': grado, 'paralelo': 'A'}

    def test_tres_cursos_precargados_y_comando_repetible(self):
        self.assertEqual(Alumno.objects.filter(colegio=self.colegio).count(), 36)
        self.assertEqual(RegistroAnual.objects.filter(gestion=2026).count(), 36)
        antes = list(RegistroAnual.objects.order_by('pk').values_list('pk', 't1', 'actualizado'))
        call_command('preparar_demo_integrada', stdout=StringIO())
        self.assertEqual(antes, list(RegistroAnual.objects.order_by('pk').values_list('pk', 't1', 'actualizado')))
        for grado in (4, 5, 6):
            respuesta = self.client.get(reverse('historial:tablero'), self.parametros(grado))
            self.assertContains(respuesta, 'Estudiantes y alertas')
            self.assertEqual(respuesta.context['total'], 11)
            self.assertEqual(respuesta.context['retirados'], 1)
            self.assertEqual(respuesta.context['conteos']['pendiente'], 1)
            visibles = self.client.get(reverse('historial:tablero'), {**self.parametros(grado), 'retirados': '1'})
            self.assertEqual(visibles.context['total'], 12)

    def test_ejemplos_reales_del_zip_importan_sin_duplicar(self):
        for grado in (4, 5, 6):
            with self.subTest(grado=grado):
                previa = previsualizar(self.archivo(grado), self.colegio, 2026, grado, 'A')
                self.assertFalse(previa['incidencias'])
                self.assertEqual(len(previa['filas']), 31)
                self.assertEqual(len(previa['diagnosticos']), 90)
                self.assertEqual(confirmar(previa), {'creados': 0, 'actualizados': 0, 'iguales': 31})
        self.assertEqual(Alumno.objects.count(), 36)
        self.assertEqual(EvaluacionContenido.objects.count(), 270)

    def test_rechaza_mezcla_de_cursos_actuales_y_antecedentes_ajenos(self):
        casos = (
            {'Notas': {'C2': 6}}, {'Notas': {'D2': 'B'}},
            {'Historial': {'A2': 'OTRO-ESTUDIANTE'}},
        )
        for cambios in casos:
            previa = previsualizar(self.archivo(cambios=cambios), self.colegio, 2026, 5, 'A')
            self.assertTrue(previa['incidencias'])
            with self.assertRaises(ValidationError):
                confirmar(previa)
        # La variación histórica de grado y paralelo pertenece a la misma cohorte.
        previa = previsualizar(self.archivo(cambios={'Historial': {'C2': 3, 'D2': 'C'}}), self.colegio, 2026, 5, 'A')
        self.assertFalse(previa['incidencias'])

    def test_metadatos_y_download_personalizado_respetan_el_destino(self):
        with self.assertRaisesMessage(ValidationError, 'otro grado o paralelo'):
            previsualizar(self.archivo(), self.colegio, 2026, 6, 'A')
        otro = UnidadEducativa.objects.create(codigo='OTRO', nombre='Otro colegio')
        with self.assertRaisesMessage(ValidationError, 'colegio o la gestión'):
            previsualizar(self.archivo(), otro, 2026, 5, 'A')
        respuesta = self.client.get(reverse('historial:plantilla'), {**self.parametros(), 'paralelo': 'B'})
        self.assertEqual(respuesta.status_code, 200)
        libro = load_workbook(BytesIO(respuesta.content), read_only=True)
        fila_curso = tuple(next(libro['Curso'].iter_rows(min_row=2, max_row=2, values_only=True)))
        self.assertEqual(fila_curso[:4], ('DEMO-INTEGRADA', 2026, 5, 'B'))
        self.assertTrue(fila_curso[4].endswith('5B'))
        self.assertIn('5.º B de 2026', libro['Instrucciones']['B2'].value)
        libro.close()

    def test_fortalezas_refuerzo_y_curriculo_segun_grado(self):
        for grado, tema in ((4, 'Ecuaciones lineales'), (5, 'Estadística descriptiva'), (6, 'La circunferencia')):
            fuerte = RegistroAnual.objects.get(alumno__codigo=f'DEMO-{grado}A-001', gestion=2026)
            incompleto = RegistroAnual.objects.get(alumno__codigo=f'DEMO-{grado}A-007', gestion=2026)
            self.assertEqual(sum(i['estado'] == 'fortaleza' for i in diagnostico_registro(fuerte)), 9)
            self.assertTrue(all(i['estado'] == 'pendiente' for i in diagnostico_registro(incompleto)))
            respuesta = self.client.get(reverse('historial:ficha', args=[fuerte.pk]))
            self.assertContains(respuesta, tema)
            self.assertContains(respuesta, 'Fortalezas observadas')

    def test_riesgo_demo_usa_t1_y_colegios_reales_quedan_pendientes(self):
        respuesta = self.client.get(reverse('historial:tablero'), self.parametros())
        filas = {f['registro'].alumno.codigo: f for f in respuesta.context['filas']}
        self.assertEqual(filas['DEMO-5A-003']['riesgo'], filas['DEMO-5A-004']['riesgo'])
        self.assertNotEqual([c['codigo'] for c in filas['DEMO-5A-003']['fortalezas']], [c['codigo'] for c in filas['DEMO-5A-004']['fortalezas']])
        self.assertIsNotNone(filas['DEMO-5A-008']['riesgo'])
        registro = filas['DEMO-5A-003']['registro']
        antes = entradas_t1(registro)
        registro.t2, registro.t3, registro.anual = 0, 100, 20
        registro.save()
        self.assertEqual(entradas_t1(registro), antes)
        self.colegio.es_demostracion = False
        self.colegio.save()
        respuesta = self.client.get(reverse('historial:tablero'), self.parametros())
        self.assertTrue(all(f['riesgo'] is None for f in respuesta.context['filas']))
        self.assertContains(respuesta, 'Predicción anual pendiente de validación')

    def test_diagnostico_invalido_bloquea_y_conflicto_revierte_notas(self):
        for cambios in ({'Diagnostico': {'C2': 3}}, {'Diagnostico': {'B2': '6-CIR'}}, {'Encuesta': {'D2': 'valor ajeno'}}):
            previa = previsualizar(self.archivo(cambios=cambios), self.colegio, 2026, 5, 'A')
            self.assertTrue(previa['incidencias'])
            with self.assertRaises(ValidationError):
                confirmar(previa)
        previa = previsualizar(self.archivo(cambios={'Notas': {'F2': 90}, 'Diagnostico': {'C2': 1}}), self.colegio, 2026, 5, 'A')
        evaluacion = EvaluacionContenido.objects.get(registro__alumno__codigo='DEMO-5A-001', contenido='5-PRO')
        evaluacion.obtenido = 0
        evaluacion.save()
        with self.assertRaisesMessage(ValidationError, 'diagnóstico cambió'):
            confirmar(previa)
        self.assertEqual(RegistroAnual.objects.get(alumno__codigo='DEMO-5A-001', gestion=2026).t1, 91)

    def test_carga_por_vista_y_permiso_para_complementos(self):
        respuesta = self.client.post(reverse('historial:cargar'), {**self.parametros(), 'archivo': self.archivo()})
        self.assertContains(respuesta, '90 resultados por contenido')
        token = respuesta.context['token']
        respuesta = self.client.post(reverse('historial:cargar'), {'accion': 'confirmar', 'token': token}, follow=True)
        self.assertContains(respuesta, 'Sin cambios: 31')
        docente = get_user_model().objects.create_user('solo_notas', is_staff=True)
        self.colegio.usuarios.add(docente)
        docente.user_permissions.add(*Permission.objects.filter(content_type__app_label='historial', codename__in=(
            'view_registroanual', 'add_alumno', 'add_registroanual', 'change_registroanual',
        )))
        self.client.force_login(docente)
        respuesta = self.client.post(reverse('historial:cargar'), {**self.parametros(), 'archivo': self.archivo()})
        self.assertEqual(respuesta.status_code, 403)

    def test_vacios_conservan_diagnostico_y_encuesta(self):
        previa = previsualizar(self.archivo(cambios={'Diagnostico': {'C2': None}, 'Encuesta': {'B2': None}}), self.colegio, 2026, 5, 'A')
        confirmar(previa)
        self.assertEqual(EvaluacionContenido.objects.get(registro__alumno__codigo='DEMO-5A-001', contenido='5-PRO').obtenido, 2)
        self.assertEqual(ContextoEstudio.objects.get(registro__alumno__codigo='DEMO-5A-001').dias_practica, 'Ninguno')

    def test_ejemplos_b_coinciden_con_inscripciones_y_limites_anuales(self):
        call_command('preparar_perfiles_demo', stdout=StringIO())
        for grado in (4, 5, 6):
            parametros = {**self.parametros(grado), 'paralelo': 'B', 'ejemplo': '1'}
            descarga = self.client.get(reverse('historial:plantilla'), parametros)
            self.assertEqual(descarga.status_code, 200)
            archivo = SimpleUploadedFile('ejemplo_b.xlsx', descarga.content)
            previa = previsualizar(archivo, self.colegio, 2026, grado, 'B')
            self.assertFalse(previa['incidencias'], previa['incidencias'])
            self.assertEqual(confirmar(previa), {'creados': 0, 'actualizados': 0, 'iguales': 31})
            grupo = RegistroAnual.objects.filter(gestion=2026, grado=grado, paralelo='B')
            self.assertEqual(grupo.count(), 12)
            for indice, nota in [('002', 50), ('011', 51), ('007', None)]:
                self.assertEqual(grupo.get(alumno__codigo=f'DEMO-{grado}B-{indice}').anual, nota)
        cuenta = get_user_model().objects.get(alumno__codigo='DEMO-5B-002')
        hash_inicial = cuenta.password
        call_command('preparar_perfiles_demo', stdout=StringIO())
        cuenta.refresh_from_db()
        self.assertEqual(cuenta.password, hash_inicial)
        self.assertEqual(Alumno.objects.filter(colegio=self.colegio).count(), 72)
