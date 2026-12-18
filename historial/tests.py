from io import BytesIO
from pathlib import Path
import re
import tempfile
import time
from zipfile import ZipFile

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import resolve, reverse
from openpyxl import load_workbook

from .importacion import previsualizar, confirmar, entradas_t1
from .models import UnidadEducativa, Alumno, RegistroAnual, Documento, Intervencion


@override_settings(ALLOWED_HOSTS=['testserver'])
class HistorialTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = get_user_model().objects.create_superuser('admin_historial', '', 'clave-prueba')
        cls.colegio = UnidadEducativa.objects.create(codigo='FICT-1', nombre='Colegio ficticio uno')
        cls.otro = UnidadEducativa.objects.create(codigo='FICT-2', nombre='Colegio ficticio dos')
        cls.docente = get_user_model().objects.create_user('docente', is_staff=True)
        cls.colegio.usuarios.add(cls.docente)
        cls.docente.user_permissions.add(*Permission.objects.filter(content_type__app_label='historial'))

    def setUp(self):
        self.client.force_login(self.admin)

    def archivo(self, cambios=None, ejemplo=True):
        # Copia desechable para probar los límites y cambios introducidos por un docente.
        ruta = Path(__file__).parent/'plantillas'/'Plantilla_historial_Matematica.xlsx'
        wb = load_workbook(ruta)
        if ejemplo:
            for n, fila in enumerate(wb['Ejemplo ficticio'].iter_rows(min_row=2, max_row=6, values_only=True), 2):
                for c, valor in enumerate(fila, 1):
                    wb['Notas'].cell(n, c, valor)
        for direccion, valor in (cambios or {}).items():
            wb['Notas'][direccion] = valor
        salida = BytesIO()
        wb.save(salida)
        wb.close()
        return SimpleUploadedFile('FICTICIO.xlsx', salida.getvalue())

    def previa(self, cambios=None, colegio=None):
        return previsualizar(self.archivo(cambios), colegio or self.colegio, 2026)

    def cargar_vista(self, cambios=None):
        return self.client.post(reverse('historial:cargar'), {
            'colegio': self.colegio.pk, 'gestion': 2026, 'grado': 5, 'paralelo': 'A',
            'archivo': self.archivo(cambios),
        })

    def test_ruta_real_y_recorrido_completo_con_cero_e_historial(self):
        self.assertEqual(resolve('/seguimiento/').view_name, 'historial:tablero')
        self.assertContains(self.client.get('/seguimiento/'), 'Historial y seguimiento')
        descarga = self.client.get(reverse('historial:plantilla'))
        self.assertEqual(descarga.status_code, 200)
        descarga.close()
        respuesta = self.cargar_vista()
        self.assertContains(respuesta, 'Confirmar carga y ver curso')
        self.assertEqual(RegistroAnual.objects.count(), 0)
        token = respuesta.context['token']
        resultado = self.client.post(reverse('historial:cargar'), {'accion': 'confirmar', 'token': token}, follow=True)
        self.assertContains(resultado, 'Creados: 5')
        if resultado.context and 'entregas' in resultado.context:
            resultado = self.client.get('/seguimiento/', {'colegio': self.colegio.pk, 'gestion': 2026, 'grado': 5, 'paralelo': 'A'})
        self.assertEqual(resultado.context['total'], 3)
        self.assertEqual(resultado.context['con_t1'], 2)
        self.assertEqual(resultado.context['sin_historial'], 2)
        alumno = Alumno.objects.get(colegio=self.colegio, codigo='FICT-0001')
        self.assertEqual(alumno.registros.count(), 3)
        registro = alumno.registros.get(gestion=2026)
        ficha = self.client.get(reverse('historial:ficha', args=[registro.pk]))
        self.assertContains(ficha, 'Cambio de paralelo')
        self.assertContains(ficha, 'Intervención docente')
        self.client.post(reverse('historial:ficha', args=[registro.pk]), {'descripcion': 'Revisar ecuaciones con apoyo guiado.'})
        self.assertEqual(Intervencion.objects.get().autor, self.admin)
        self.client.post(reverse('historial:cargar'), {'accion': 'confirmar', 'token': token})
        self.assertEqual(RegistroAnual.objects.count(), 5)

    def test_mismo_codigo_en_otro_colegio_no_mezcla_registros(self):
        confirmar(self.previa())
        confirmar(self.previa({'F4': 80}, colegio=self.otro))
        self.assertEqual(Alumno.objects.filter(codigo='FICT-0001').count(), 2)
        self.assertEqual(RegistroAnual.objects.get(alumno__colegio=self.colegio, alumno__codigo='FICT-0001', gestion=2026).t1, 60)
        self.assertEqual(RegistroAnual.objects.get(alumno__colegio=self.otro, alumno__codigo='FICT-0001', gestion=2026).t1, 80)
        self.client.force_login(self.docente)
        for colegio in (self.colegio, self.otro):
            r = RegistroAnual.objects.get(alumno__colegio=colegio, alumno__codigo='FICT-0001', gestion=2026)
            self.assertEqual(self.client.get(reverse('historial:ficha', args=[r.pk])).status_code, 200 if colegio == self.colegio else 404)
        response = self.client.get('/seguimiento/', {'colegio': self.otro.pk, 'gestion': 2026, 'grado': 5, 'paralelo': 'A'})
        self.assertEqual(response.context['total'], 0)
        self.assertTrue(response.context['form'].errors)

    def test_rechaza_lote_completo_con_filas_invalidas(self):
        for cambios in (
            {'A2': 123}, {'A2': ''}, {'B2': 2023}, {'B2': 2027},
            {'C2': 7}, {'F2': 101}, {'F2': -1}, {'F2': True}, {'F2': 'NaN'},
            {'F2': '=20+30'}, {'F2': 5.123}, {'E2': 'ANTIGUO'},
            {'B3': 2024}, {'J2': 'a'*181},
        ):
            with self.subTest(cambios=cambios):
                previa = self.previa(cambios)
                self.assertTrue(previa['incidencias'])
                with self.assertRaises(ValidationError):
                    confirmar(previa)
                self.assertEqual(Alumno.objects.count(), 0)
                self.assertEqual(RegistroAnual.objects.count(), 0)

    def test_archivo_invalido_o_vacio(self):
        for archivo in (SimpleUploadedFile('falso.xlsx', b'texto'), self.archivo(ejemplo=False)):
            with self.assertRaises(ValidationError):
                previsualizar(archivo, self.colegio, 2026)

    def archivo_con_dimension(self, archivo, referencia=None):
        """Reproduce XLSX de generadores que omiten o declaran mal el rango."""
        salida = BytesIO()
        with ZipFile(BytesIO(archivo.read())) as original, ZipFile(salida, 'w') as nuevo:
            for elemento in original.infolist():
                contenido = original.read(elemento.filename)
                if elemento.filename.startswith('xl/worksheets/') and elemento.filename.endswith('.xml'):
                    dimension = b'' if referencia is None else f'<dimension ref="{referencia}"/>'.encode()
                    contenido = re.sub(rb'<dimension\b[^>]*/>', dimension, contenido)
                nuevo.writestr(elemento, contenido)
        return SimpleUploadedFile('DIMENSIONES.xlsx', salida.getvalue())

    def test_plantilla_original_sin_dimensiones_muestra_validacion(self):
        ruta = Path(__file__).parent / 'plantillas' / 'Plantilla_historial_Matematica.xlsx'
        archivo = SimpleUploadedFile(ruta.name, ruta.read_bytes())
        with self.assertRaisesMessage(ValidationError, 'La hoja Notas está vacía'):
            previsualizar(archivo, self.colegio, 2026)
        respuesta = self.client.post(reverse('historial:cargar'), {
            'colegio': self.colegio.pk, 'gestion': 2026, 'grado': 5, 'paralelo': 'A',
            'archivo': SimpleUploadedFile(ruta.name, ruta.read_bytes()),
        })
        self.assertContains(respuesta, 'La hoja Notas está vacía')
        self.assertFalse(RegistroAnual.objects.exists())

    def test_carga_y_confirmacion_sin_dimensiones_o_con_rango_incompleto(self):
        for referencia in (None, 'A1:A1'):
            with self.subTest(referencia=referencia):
                respuesta = self.client.post(reverse('historial:cargar'), {
                    'colegio': self.colegio.pk, 'gestion': 2026, 'grado': 5, 'paralelo': 'A',
                    'archivo': self.archivo_con_dimension(self.archivo(), referencia),
                })
                self.assertContains(respuesta, 'Confirmar carga y ver curso')
                previa = respuesta.context['previa']
                self.assertEqual(len(previa['filas']), 5)
                self.assertFalse(previa['incidencias'])
                token = respuesta.context['token']
                resultado = self.client.post(reverse('historial:cargar'), {
                    'accion': 'confirmar', 'token': token,
                }, follow=True)
                self.assertContains(resultado, 'Carga confirmada')
                self.assertEqual(RegistroAnual.objects.count(), 5)
                self.assertEqual(RegistroAnual.objects.get(alumno__codigo='FICT-0002').t1, 0)
                self.assertIsNone(RegistroAnual.objects.get(alumno__codigo='FICT-0003').t1)

    def test_limites_de_filas_y_columnas_sin_dimensiones(self):
        for referencia in (None, 'A1:A1'):
            with self.subTest(referencia=referencia):
                archivo = self.archivo_con_dimension(self.archivo({'L2': 'dato extra'}), referencia)
                with self.assertRaisesMessage(ValidationError, '11 columnas'):
                    previsualizar(archivo, self.colegio, 2026)
                archivo = self.archivo_con_dimension(self.archivo({'A1502': 'FICT-9999'}), referencia)
                with self.assertRaisesMessage(ValidationError, 'Se permiten 1500 filas'):
                    previsualizar(archivo, self.colegio, 2026)
                self.assertFalse(RegistroAnual.objects.exists())

    def test_notas_vacias_conservan_valores_y_cero_los_actualiza(self):
        confirmar(self.previa())
        r = RegistroAnual.objects.get(alumno__codigo='FICT-0001', gestion=2024)
        fecha = r.actualizado
        conteos = confirmar(self.previa({'F2': None}))
        self.assertEqual(conteos['iguales'], 5)
        r.refresh_from_db()
        self.assertEqual(r.t1, 55)
        self.assertEqual(r.actualizado, fecha)
        confirmar(self.previa({'F2': 0}))
        r.refresh_from_db()
        self.assertEqual(r.t1, 0)

    def test_conflicto_revierte_todas_las_filas_del_lote(self):
        confirmar(self.previa())
        pendiente = self.previa({'F2': 10, 'F3': 20})
        RegistroAnual.objects.filter(alumno__codigo='FICT-0001', gestion=2025).update(t1=90)
        with self.assertRaises(ValidationError):
            confirmar(pendiente)
        self.assertEqual(RegistroAnual.objects.get(alumno__codigo='FICT-0001', gestion=2024).t1, 55)

    def test_contrato_t1_excluye_cierre_actual_y_otras_gestiones(self):
        confirmar(self.previa())
        r = RegistroAnual.objects.get(alumno__codigo='FICT-0001', gestion=2026)
        antes = entradas_t1(r)
        r.t2, r.t3, r.anual = 1, 100, 95
        r.save()
        self.assertEqual(entradas_t1(r), antes)
        self.assertEqual(len(antes['historial']), 2)
        self.assertNotIn('t2', antes)
        self.assertEqual(antes['historial'][0]['gestion'], 2024)
        nuevo = RegistroAnual.objects.get(alumno__codigo='FICT-0002')
        self.assertEqual(entradas_t1(nuevo)['t1_actual'], 0)
        self.assertEqual(entradas_t1(nuevo)['historial'], [])

    def test_expiracion_revocacion_y_csrf(self):
        self.client.force_login(self.docente)
        respuesta = self.cargar_vista()
        token = respuesta.context['token']
        self.colegio.usuarios.remove(self.docente)
        self.assertEqual(self.client.post(reverse('historial:cargar'), {'accion': 'confirmar', 'token': token}).status_code, 404)
        self.assertEqual(RegistroAnual.objects.count(), 0)
        self.colegio.usuarios.add(self.docente)
        sesion = self.client.session
        datos = sesion['cargas_historial']
        datos[token]['creada'] = time.time()-1801
        sesion['cargas_historial'] = datos
        sesion.save()
        self.assertEqual(self.client.post(reverse('historial:cargar'), {'accion': 'confirmar', 'token': token}).status_code, 302)
        self.assertEqual(RegistroAnual.objects.count(), 0)
        seguro = Client(enforce_csrf_checks=True)
        seguro.force_login(self.admin)
        self.assertEqual(seguro.post(reverse('historial:cargar'), {'accion': 'confirmar', 'token': token}).status_code, 403)

    def test_documentos_privados_por_colegio_y_tipo_real(self):
        with tempfile.TemporaryDirectory() as carpeta, self.settings(MEDIA_ROOT=carpeta):
            url = reverse('historial:documentos', args=[self.colegio.pk])
            respuesta = self.client.post(url, {'tipo': 'ENTREVISTA', 'titulo': 'Entrevista ficticia',
                'archivo': SimpleUploadedFile('entrevista.pdf', b'%PDF-1.4\nprueba ficticia')})
            self.assertEqual(respuesta.status_code, 302)
            doc = Documento.objects.get()
            self.assertEqual(doc.colegio, self.colegio)
            descarga = reverse('historial:descargar_documento', args=[doc.pk])
            respuesta = self.client.get(descarga)
            self.assertEqual(respuesta.status_code, 200)
            self.assertIn('attachment;', respuesta['Content-Disposition'])
            respuesta.close()
            self.client.force_login(self.docente)
            self.colegio.usuarios.remove(self.docente)
            self.assertEqual(self.client.get(descarga).status_code, 404)
            self.colegio.usuarios.add(self.docente)
            respuesta = self.client.post(url, {'tipo': 'ANEXO', 'titulo': 'Falso PDF',
                'archivo': SimpleUploadedFile('archivo.pdf', b'<html>no pdf</html>')})
            self.assertContains(respuesta, 'El contenido no coincide')
            self.assertEqual(Documento.objects.count(), 1)

    def test_solo_lectura_y_anonimo(self):
        lector = get_user_model().objects.create_user('lector', is_staff=True)
        lector.user_permissions.add(Permission.objects.get(content_type__app_label='historial', codename='view_registroanual'))
        self.colegio.usuarios.add(lector)
        self.client.force_login(lector)
        self.assertEqual(self.client.get('/seguimiento/').status_code, 200)
        self.assertEqual(self.client.get(reverse('historial:cargar')).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get('/seguimiento/').status_code, 302)

    def test_repitencia_y_retirado_no_se_confunden_con_promocion(self):
        confirmar(self.previa({'C3': 3, 'E5': 'RETIRADO'}))
        self.assertEqual(RegistroAnual.objects.get(alumno__codigo='FICT-0001', gestion=2025).grado, 3)
        respuesta = self.client.get('/seguimiento/', {'colegio': self.colegio.pk, 'gestion': 2026, 'grado': 5, 'paralelo': 'A'})
        self.assertEqual(respuesta.context['total'], 2)
