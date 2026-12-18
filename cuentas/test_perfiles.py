from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from openpyxl import Workbook, load_workbook

from historial.models import AsignacionDocente, Documento, Intervencion, RegistroAnual, UnidadEducativa
from .acceso import cursos_para
from .services import baja_cuenta, crear_curso, crear_persona, crear_unidad, restablecer


@override_settings(MODO_DEMOSTRACION=True)
class PerfilesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        Usuario = get_user_model()
        cls.admin = Usuario.objects.create_superuser('admin_perfiles', '', 'clave-prueba')
        cls.unidad, cls.entrega_dir = crear_unidad(cls.admin, 'MAP-TAR', 'Unidad educativa ejemplo', 2002, 'Directora de prueba')
        cls.director = Usuario.objects.get(username=cls.entrega_dir['usuario'])
        cls.curso_a = crear_curso(cls.admin, cls.unidad, 2026, 4, 'A')
        cls.curso_b = crear_curso(cls.admin, cls.unidad, 2026, 4, 'B')
        cls.docente, cls.entrega_doc = crear_persona(cls.admin, cls.unidad, 'DOCENTE', 'DOC-001', 'Docente de prueba', cls.curso_a)
        cls.estudiante, cls.entrega_est = crear_persona(cls.admin, cls.unidad, 'ESTUDIANTE', 'MAT-001', 'Estudiante uno', cls.curso_a)
        cls.otro_estudiante, _ = crear_persona(cls.admin, cls.unidad, 'ESTUDIANTE', 'MAT-002', 'Estudiante dos', cls.curso_b)
        cls.otra, _ = crear_unidad(cls.admin, 'MAPTAR', 'Otra unidad', 2002, 'Otro director')
        cls.otro_curso = crear_curso(cls.admin, cls.otra, 2026, 4, 'A')
        cls.otro_colegio, _ = crear_persona(cls.admin, cls.otra, 'ESTUDIANTE', 'MAT-001', 'Otra identidad', cls.otro_curso)
        for cuenta in Usuario.objects.all():
            cuenta.cambiar_clave = False
            cuenta.save(update_fields=['cambiar_clave'])
        cls.registro = cls.estudiante.alumno.registros.get(gestion=2026)
        cls.registro.t1, cls.registro.anual = 50, 50
        cls.registro.save()
        segundo = cls.otro_estudiante.alumno.registros.get(gestion=2026)
        segundo.t1, segundo.anual = 51, 51
        segundo.save()

    def entrar(self, cuenta):
        self.client.force_login(cuenta)

    def test_destinos_y_cambio_inicial_de_clave(self):
        for cuenta, destino in ((self.admin, 'administracion'), (self.director, 'direccion'), (self.docente, 'docencia'), (self.estudiante, 'mi_seguimiento')):
            self.entrar(cuenta)
            self.assertRedirects(self.client.get(reverse('cuentas:inicio')), reverse(f'cuentas:{destino}'))
        self.estudiante.cambiar_clave = True
        self.estudiante.save(update_fields=['cambiar_clave'])
        self.client.logout()
        self.client.post('/acceso/', {'username': self.estudiante.username, 'password': self.entrega_est['clave']})
        self.assertRedirects(self.client.get('/mi-seguimiento/'), '/acceso/cambiar-clave/')
        respuesta = self.client.post('/acceso/cambiar-clave/', {
            'old_password': self.entrega_est['clave'], 'new_password1': 'Personal-2026-ejemplo-fuerte', 'new_password2': 'Personal-2026-ejemplo-fuerte',
        })
        self.assertEqual(respuesta.status_code, 302)
        self.estudiante.refresh_from_db()
        self.assertFalse(self.estudiante.cambiar_clave)
        self.assertTrue(self.estudiante.check_password('Personal-2026-ejemplo-fuerte'))

    def test_credenciales_individuales_hash_y_reutilizacion(self):
        for entrega, cuenta in ((self.entrega_dir, self.director), (self.entrega_doc, self.docente), (self.entrega_est, self.estudiante)):
            self.assertRegex(entrega['clave'], r'^[a-z]{20}$')
            self.assertTrue(cuenta.check_password(entrega['clave']))
            self.assertNotEqual(cuenta.password, entrega['clave'])
            self.assertEqual(cuenta.username, cuenta.username.lower())
        self.assertNotEqual(self.entrega_dir['clave'], self.entrega_doc['clave'])
        antes = self.estudiante.password
        reutilizado, entrega = crear_persona(self.director, self.unidad, 'ESTUDIANTE', 'MAT-001', curso=self.curso_a)
        self.assertEqual(reutilizado.pk, self.estudiante.pk)
        self.assertIsNone(entrega)
        self.assertEqual(reutilizado.password, antes)
        self.assertNotEqual(self.estudiante.username, self.otro_colegio.username)
        self.assertEqual(self.estudiante.codigo, self.otro_colegio.codigo)

    def test_dos_directores_y_proteccion_del_ultimo(self):
        with self.assertRaises(ValidationError):
            baja_cuenta(self.admin, self.director)
        segundo, _ = crear_persona(self.admin, self.unidad, 'DIRECTOR', nombres='Segundo director')
        self.assertNotEqual(segundo.codigo, self.director.codigo)
        baja_cuenta(self.admin, self.director)
        self.assertEqual(get_user_model().objects.filter(unidad=self.unidad, perfil='DIRECTOR', is_active=True).count(), 1)
        with self.assertRaises(ValidationError):
            baja_cuenta(self.admin, segundo)

    def test_paneles_academico_y_cuentas_por_rol(self):
        for cuenta, titulo in ((self.admin, 'Administración general'), (self.director, 'Dirección de unidad educativa'), (self.docente, 'Mis cursos de Matemática')):
            self.entrar(cuenta)
            self.assertContains(self.client.get(reverse('cuentas:inicio'), follow=True), titulo)
            self.assertContains(self.client.get(reverse('cuentas:academico')), 'Académico')
        for cuenta in (self.director, self.docente, self.estudiante):
            self.entrar(cuenta)
            self.assertEqual(self.client.get(reverse('cuentas:cuentas')).status_code, 403)
            self.assertEqual(self.client.post(reverse('cuentas:cuenta_editar', args=[self.estudiante.pk]), {'accion': 'restablecer'}).status_code, 403)

    def test_aislamiento_unidad_curso_y_documentos(self):
        self.entrar(self.docente)
        ajeno = self.otro_estudiante.alumno.registros.get(gestion=2026)
        externo = self.otro_colegio.alumno.registros.get(gestion=2026)
        for registro in (ajeno, externo):
            self.assertEqual(self.client.get(reverse('historial:ficha', args=[registro.pk])).status_code, 404)
        respuesta = self.client.get('/seguimiento/', {'colegio': self.unidad.pk, 'gestion': 2026, 'grado': 4, 'paralelo': 'B'})
        self.assertEqual(respuesta.context['total'], 0)
        self.assertTrue(respuesta.context['form'].errors)
        self.assertEqual(self.client.get(reverse('historial:plantilla'), {'colegio': self.otra.pk, 'gestion': 2026, 'grado': 4, 'paralelo': 'A'}).status_code, 404)
        with TemporaryDirectory() as carpeta, self.settings(MEDIA_ROOT=carpeta):
            documento = Documento.objects.create(colegio=self.unidad, curso=self.curso_b, tipo='ANEXO', titulo='Reservado de otro curso', autor=self.admin,
                archivo=SimpleUploadedFile('prueba.pdf', b'%PDF-1.4\nprueba'), nombre_original='prueba.pdf')
            self.assertEqual(self.client.get(reverse('historial:descargar_documento', args=[documento.pk])).status_code, 404)
        self.entrar(self.director)
        self.assertEqual(self.client.get(reverse('historial:ficha', args=[ajeno.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse('historial:ficha', args=[externo.pk])).status_code, 404)

    def test_estudiante_consulta_propia_y_notas_reservadas(self):
        Intervencion.objects.create(registro=self.registro, autor=self.director, descripcion='INTERNO_RESERVADO_DIRECTOR')
        self.entrar(self.estudiante)
        respuesta = self.client.get('/mi-seguimiento/', {'alumno': self.otro_estudiante.alumno_id})
        self.assertContains(respuesta, 'Mi seguimiento académico')
        self.assertNotContains(respuesta, 'INTERNO_RESERVADO_DIRECTOR')
        self.assertNotContains(respuesta, self.otro_estudiante.codigo)
        for ruta in ('/seguimiento/', '/seguimiento/cargar/', '/matematica/vista-previa/', '/matematica/prediccion-anual/', '/panel/academico/'):
            self.assertEqual(self.client.get(ruta).status_code, 403)
        self.assertEqual(self.client.get(reverse('historial:ficha', args=[self.registro.pk])).status_code, 403)

    def test_docente_crea_curso_y_no_se_apropia_del_existente(self):
        nuevo = crear_curso(self.docente, self.unidad, 2026, 5, 'A')
        self.assertTrue(AsignacionDocente.objects.filter(docente=self.docente, curso=nuevo, activa=True).exists())
        with self.assertRaises(ValidationError):
            crear_curso(self.docente, self.unidad, 2026, 4, 'B')
        with self.assertRaises(PermissionDenied):
            crear_persona(self.docente, self.unidad, 'DOCENTE', 'DOC-OTRO', curso=self.curso_a)
        with self.assertRaises(PermissionDenied):
            crear_persona(self.director, self.unidad, 'DIRECTOR', 'DIR-OTRO')

    def test_cambio_de_curso_conserva_identidad_clave_y_notas(self):
        self.entrar(self.director)
        password = self.estudiante.password
        respuesta = self.client.post(reverse('cuentas:cambiar_curso'), {'registro': self.registro.pk, 'curso': self.curso_b.pk})
        self.assertEqual(respuesta.status_code, 302)
        self.registro.refresh_from_db()
        self.estudiante.refresh_from_db()
        self.assertEqual(self.registro.paralelo, 'B')
        self.assertEqual(self.registro.t1, 50)
        self.assertEqual(self.registro.movimientos.count(), 1)
        self.assertEqual(self.estudiante.password, password)
        self.assertEqual(self.estudiante.alumno.registros.filter(gestion=2026).count(), 1)

    def test_anual_50_51_y_sin_nota_en_indicadores(self):
        otro, _ = crear_persona(self.admin, self.unidad, 'ESTUDIANTE', 'MAT-003', curso=self.curso_a)
        self.entrar(self.director)
        respuesta = self.client.get('/seguimiento/', {'colegio': self.unidad.pk, 'gestion': 2026, 'grado': 4, 'paralelo': 'A'})
        self.assertEqual(respuesta.context['anuales_validas'], 1)
        self.assertEqual(respuesta.context['anuales_bajas'], 1)
        self.assertEqual(respuesta.context['porcentaje_anual'], 100)
        respuesta = self.client.get('/seguimiento/', {'colegio': self.unidad.pk, 'gestion': 2026, 'grado': 4, 'paralelo': 'B'})
        self.assertEqual(respuesta.context['anuales_validas'], 1)
        self.assertEqual(respuesta.context['anuales_bajas'], 0)

    def catalogo(self, filas):
        wb = Workbook()
        wb.active.title = 'Catalogo'
        wb.active.append(('Código', 'Nombres'))
        for fila in filas:
            wb.active.append(fila)
        salida = BytesIO()
        wb.save(salida)
        return SimpleUploadedFile('estudiantes.xlsx', salida.getvalue())

    def test_catalogos_confirman_sin_duplicar_y_revalidan_asignaciones(self):
        self.entrar(self.docente)
        seleccion = {'unidad': self.unidad.pk, 'gestion': 2026, 'tipo': 'ESTUDIANTES', 'curso': self.curso_a.pk}
        respuesta = self.client.post(reverse('cuentas:catalogos'), {**seleccion, 'archivo': self.catalogo([('NUEVO-01', 'Alumno nuevo')])})
        token = respuesta.context['token']
        resultado = self.client.post(reverse('cuentas:catalogos'), {'accion': 'confirmar', 'token': token})
        self.assertContains(resultado, 'Clave temporal de entrega')
        cuenta = get_user_model().objects.get(unidad=self.unidad, codigo='NUEVO-01')
        password = cuenta.password
        respuesta = self.client.post(reverse('cuentas:catalogos'), {**seleccion, 'archivo': self.catalogo([('NUEVO-01', 'Alumno nuevo')])})
        self.client.post(reverse('cuentas:catalogos'), {'accion': 'confirmar', 'token': respuesta.context['token']})
        cuenta.refresh_from_db()
        self.assertEqual(cuenta.password, password)
        respuesta = self.client.post(reverse('cuentas:catalogos'), {**seleccion, 'archivo': self.catalogo([('NUEVO-02', 'Otro alumno')])})
        token = respuesta.context['token']
        AsignacionDocente.objects.filter(docente=self.docente, curso=self.curso_a).update(activa=False)
        self.assertEqual(self.client.post(reverse('cuentas:catalogos'), {'accion': 'confirmar', 'token': token}).status_code, 403)
        self.assertFalse(get_user_model().objects.filter(unidad=self.unidad, codigo='NUEVO-02').exists())

    def test_reset_es_individual_y_clave_no_aparece_en_listado(self):
        self.entrar(self.admin)
        respuesta = self.client.post(reverse('cuentas:cuenta_editar', args=[self.estudiante.pk]), {'accion': 'restablecer'})
        entrega = respuesta.context['entregas'][0]
        self.assertContains(respuesta, entrega['clave'])
        self.assertIn('no-store', respuesta['Cache-Control'])
        listado = self.client.get(reverse('cuentas:cuentas'))
        self.assertNotContains(listado, entrega['clave'])
        self.estudiante.refresh_from_db()
        self.assertTrue(self.estudiante.cambiar_clave)
        self.assertTrue(self.estudiante.check_password(entrega['clave']))

    def test_plantilla_primero_sexto_y_codigo_de_curso(self):
        self.entrar(self.admin)
        for grado in (1, 6):
            curso = crear_curso(self.admin, self.unidad, 2026, grado, 'A')
            respuesta = self.client.get(reverse('historial:plantilla'), {'colegio': self.unidad.pk, 'gestion': 2026, 'grado': grado, 'paralelo': 'A'})
            wb = load_workbook(BytesIO(respuesta.content), read_only=True)
            self.assertIn('Historial', wb.sheetnames)
            self.assertIn('Diagnostico', wb.sheetnames)
            self.assertEqual(wb['Curso']['E1'].value, 'Código de curso')
            self.assertEqual(wb['Curso']['E2'].value, curso.codigo)
            wb.close()

    def fixture(self, nombre):
        ruta = Path(__file__).resolve().parents[1] / 'academico' / 'fixtures' / nombre
        return SimpleUploadedFile(nombre, ruta.read_bytes())

    def test_centralizador_y_boletin_reutilizan_lector_en_ambito_unidad(self):
        for anio, nombre in ((2024, 'matematica_ficticia_2024.xlsx'), (2025, 'matematica_ficticia_2025.xlsx')):
            curso = crear_curso(self.admin, self.unidad, anio, 1, 'A')
            crear_persona(self.admin, self.unidad, 'DOCENTE', 'DOC-001', curso=curso)
            crear_persona(self.admin, self.unidad, 'ESTUDIANTE', 'FICT-OK', curso=curso)
            crear_persona(self.admin, self.unidad, 'ESTUDIANTE', 'FICT-DUP', curso=curso)
            self.entrar(self.docente)
            cantidad = RegistroAnual.objects.count()
            respuesta = self.client.post(reverse('cuentas:vista_previa'), {'curso': curso.pk, 'archivos': self.fixture(nombre)})
            self.assertContains(respuesta, 'Cobertura del archivo')
            resultado = respuesta.context['resultados'][0]
            t1 = next(f for f in resultado['filas'] if f['codigo'] == 'FICT-OK' and f['periodo'] == 'T1')
            self.assertEqual(t1['nota'], 0)
            self.assertEqual(t1['estado'], 'Válida')
            self.assertEqual(resultado['coberturas'][0]['periodos'][0]['utilizables'], 1)
            self.assertEqual(RegistroAnual.objects.count(), cantidad)
            self.assertTrue(any('duplicado' in i[2] for i in resultado['incidencias']))

    def test_cz_solo_hoja_autorizada_t1_cero_y_prediccion_equivalente(self):
        crear_persona(self.admin, self.unidad, 'ESTUDIANTE', 'FICT-CZA-1', curso=self.curso_a)
        self.unidad.es_demostracion = True
        self.unidad.save()
        self.entrar(self.docente)
        respuesta = self.client.post(reverse('cuentas:prediccion'), {'curso': self.curso_a.pk, 'archivos': self.fixture('matematica_ficticia_cz.xlsx'), 'accion': 'previsualizar', 'archivo_demo': 'on'})
        self.assertNotContains(respuesta, 'FICT-CZB-1')
        resultado = respuesta.context['resultados'][0]
        self.assertTrue(all(f['paralelo'] == 'A' and f['periodo'] == 'T1' for f in resultado['filas']))
        nota = next(f['nota'] for f in resultado['filas'] if f['codigo'] == 'FICT-CZA-1')
        manual = self.client.post(reverse('cuentas:prediccion'), {'curso': self.curso_a.pk, 'accion': 'simular', 't1': 0})
        extraida = self.client.post(reverse('cuentas:prediccion'), {'curso': self.curso_a.pk, 'accion': 'simular', 't1': nota, 'origen': 'archivo', 'archivo_demo': 'on'})
        self.assertEqual(manual.context['prediccion'], extraida.context['prediccion'])
        self.assertContains(manual, 'Gestión escolar de la consulta 2026')
        self.assertContains(manual, 'Gestión de entrenamiento del modelo 2025')
        self.assertContains(manual, 'Demostración con datos ficticios')
        institucional = self.client.post(reverse('cuentas:prediccion'), {'curso': self.curso_a.pk, 'accion': 'simular', 't1': nota, 'origen': 'archivo'})
        self.assertIsNone(institucional.context['prediccion'])
        self.unidad.es_demostracion = False
        self.unidad.save()
        pendiente = self.client.post(reverse('cuentas:prediccion'), {'curso': self.curso_a.pk, 'accion': 'simular', 't1': 0})
        self.assertIsNone(pendiente.context['prediccion'])
        self.assertContains(pendiente, 'Predicción pendiente de validación')

    def test_confirmacion_de_notas_revalida_curso_y_no_filtra_claves(self):
        self.entrar(self.admin)
        self.unidad.es_demostracion = True
        self.unidad.save()
        from historial.planillas import planilla_curso
        datos = planilla_curso(self.unidad, 2026, 4, 'A')
        libro = load_workbook(BytesIO(datos))
        libro['Notas'].append(['NUEVO-NOTA', 2026, 4, 'A', 'NUEVO', 0, None, None, None, 'Prueba ficticia', ''])
        salida = BytesIO()
        libro.save(salida)
        self.entrar(self.docente)
        seleccion = {'colegio': self.unidad.pk, 'gestion': 2026, 'grado': 4, 'paralelo': 'A'}
        respuesta = self.client.post('/seguimiento/cargar/', {**seleccion, 'archivo': SimpleUploadedFile('nuevo.xlsx', salida.getvalue())})
        token = respuesta.context['token']
        AsignacionDocente.objects.filter(docente=self.docente, curso=self.curso_a).update(activa=False)
        self.assertEqual(self.client.post('/seguimiento/cargar/', {'accion': 'confirmar', 'token': token}).status_code, 403)
        self.assertFalse(get_user_model().objects.filter(unidad=self.unidad, codigo='NUEVO-NOTA').exists())
        AsignacionDocente.objects.filter(docente=self.docente, curso=self.curso_a).update(activa=True)
        resultado = self.client.post('/seguimiento/cargar/', {'accion': 'confirmar', 'token': token})
        self.assertContains(resultado, 'cuentas de estudiantes creadas')
        self.assertTrue(get_user_model().objects.filter(unidad=self.unidad, codigo='NUEVO-NOTA', perfil='ESTUDIANTE').exists())

    def test_operacion_unidad_director_es_atomica_y_normaliza_nombre(self):
        self.assertEqual(self.unidad.nombre, 'UNIDAD EDUCATIVA EJEMPLO')
        self.assertEqual(self.unidad.anio_creacion, 2002)
        self.assertTrue(self.unidad.operativa)
        antes = UnidadEducativa.objects.count()
        with self.assertRaises(ValidationError):
            crear_unidad(self.admin, 'COD-INVALIDO', 'Prueba', 99, 'Director')
        self.assertEqual(UnidadEducativa.objects.count(), antes)

    def test_alta_administrador_y_bloqueo_admin_nativo_para_docente(self):
        self.entrar(self.admin)
        respuesta = self.client.post(reverse('cuentas:administrador_nuevo'), {'nombres': 'Otra administración'})
        self.assertContains(respuesta, 'Clave temporal de entrega')
        entrega = respuesta.context['entregas'][0]
        cuenta = get_user_model().objects.get(username=entrega['usuario'])
        self.assertTrue(cuenta.is_superuser and cuenta.cambiar_clave)
        self.docente.is_staff = True
        self.docente.save(update_fields=['is_staff'])
        self.entrar(self.docente)
        self.assertEqual(self.client.get('/admin/').status_code, 302)

    def test_retiro_o_edicion_requiere_alternativa_para_docente_activo(self):
        self.entrar(self.director)
        asignacion = self.docente.asignaciones.get(curso=self.curso_a)
        for tipo, pk in [('asignacion', asignacion.pk), ('curso', self.curso_a.pk)]:
            respuesta = self.client.post(reverse('cuentas:retirar', args=[tipo, pk]), follow=True)
            self.assertContains(respuesta, 'Antes del retiro')
        respuesta = self.client.post(reverse('cuentas:curso_editar', args=[self.curso_a.pk]), {'codigo': self.curso_a.codigo})
        self.assertContains(respuesta, 'Antes del retiro')
        self.curso_a.refresh_from_db()
        asignacion.refresh_from_db()
        self.assertTrue(self.curso_a.activo and asignacion.activa)
        crear_persona(self.director, self.unidad, 'DOCENTE', self.docente.codigo, curso=self.curso_b)
        self.client.post(reverse('cuentas:retirar', args=['asignacion', asignacion.pk]))
        asignacion.refresh_from_db()
        self.assertFalse(asignacion.activa)
        self.assertEqual(list(cursos_para(self.docente)), [self.curso_b])

    def test_catalogo_no_admite_dos_codigos_para_el_mismo_grupo(self):
        from .catalogos import revisar, CABECERAS
        libro = Workbook()
        hoja = libro.active
        hoja.title = 'Catalogo'
        hoja.append(CABECERAS['CURSOS'])
        hoja.append(['NUEVO-5A', 5, 'A'])
        hoja.append(['OTRO-5A', 5, 'A'])
        salida = BytesIO()
        libro.save(salida)
        _, errores = revisar(SimpleUploadedFile('cursos.xlsx', salida.getvalue()), 'CURSOS',
                            self.unidad, 2026, None, self.director)
        self.assertEqual([e['fila'] for e in errores], [3])
        self.assertIn('otra fila', errores[0]['mensaje'])

    def test_reactivacion_docente_requiere_asignacion(self):
        self.entrar(self.admin)
        baja_cuenta(self.admin, self.docente)
        self.docente.asignaciones.update(activa=False)
        respuesta = self.client.post(reverse('cuentas:cuenta_editar', args=[self.docente.pk]), {
            'username': self.docente.username, 'is_active': 'on',
        })
        self.assertContains(respuesta, 'asignación vigente')
        self.docente.refresh_from_db()
        self.assertFalse(self.docente.is_active)

    def test_baja_confirmada_elimina_solo_la_unidad_elegida(self):
        from historial.models import BajaUnidad
        ruta = reverse('cuentas:unidad_eliminar', args=[self.unidad.pk])
        self.entrar(self.director)
        self.assertEqual(self.client.post(ruta, {'codigo': self.unidad.codigo}).status_code, 403)
        self.entrar(self.admin)
        self.client.post(ruta, {'codigo': 'distinto'})
        self.assertTrue(UnidadEducativa.objects.filter(pk=self.unidad.pk).exists())
        self.assertEqual(self.client.post(ruta, {'codigo':self.unidad.codigo}).status_code, 302)
        self.assertFalse(UnidadEducativa.objects.filter(pk=self.unidad.pk).exists())
        self.assertTrue(BajaUnidad.objects.filter(codigo=self.unidad.codigo).exists())
        self.assertTrue(RegistroAnual.objects.filter(alumno__colegio=self.otra).exists())

    def test_grupos_desde_menu_y_desde_enlace_previo(self):
        from django.contrib.auth.models import Group
        self.entrar(self.admin)
        self.assertContains(self.client.get('/admin/auth/group/', follow=True), 'Grupos y permisos')
        self.client.post(reverse('cuentas:grupo_nuevo'), {'name':'Apoyo académico'})
        grupo = Group.objects.get(name='Apoyo académico')
        self.client.post(reverse('cuentas:grupo_editar', args=[grupo.pk]), {'name':'Apoyo de aula'})
        grupo.refresh_from_db()
        self.assertEqual(grupo.name, 'Apoyo de aula')
        self.entrar(self.docente)
        self.assertEqual(self.client.get(reverse('cuentas:grupos')).status_code, 403)

    def test_autoevaluacion_seis_grados_y_carga_aislada(self):
        from historial.models import Autoevaluacion
        url = reverse('historial:aptitudes')
        seleccion = {'colegio':self.unidad.pk, 'gestion':2026, 'grado':4, 'paralelo':'A', 'trimestre':'1'}
        preguntas = set()
        self.entrar(self.admin)
        for grado in range(1,7):
            respuesta = self.client.get(url, {**seleccion, 'grado':grado})
            libro = load_workbook(BytesIO(respuesta.content))
            preguntas.add(tuple(next(libro['Respuestas'].values)))
            self.assertEqual(libro['Curso']['D2'].value, grado)
            self.assertEqual(libro['Respuestas'].max_column, 10)
        self.assertEqual(len(preguntas), 6)
        self.entrar(self.docente)
        libro = load_workbook(BytesIO(self.client.get(url, seleccion).content))
        hoja = libro['Respuestas']
        self.assertEqual(hoja['A2'].value, self.estudiante.codigo)
        hoja['B2'] = 'Casi siempre'
        def subir(paralelo='A'):
            buffer = BytesIO()
            libro.save(buffer)
            return self.client.post(url, {**seleccion, 'paralelo':paralelo, 'aptitudes':SimpleUploadedFile('test.xlsx', buffer.getvalue())})
        self.assertEqual(subir('B').status_code, 403)
        hoja['C2'] = 'No válido'
        self.assertEqual(subir().status_code, 302)
        self.assertFalse(Autoevaluacion.objects.exists())
        hoja['C2'] = None
        for _ in range(2):
            previa = subir()
            self.assertContains(previa, 'Confirmar respuestas')
            self.assertEqual(self.client.post(url, {'accion':'confirmar','token':previa.context['token']}).status_code,302)
        self.assertEqual(Autoevaluacion.objects.get().respuestas, {'P1':'Casi siempre'})
        self.entrar(self.estudiante)
        self.assertContains(self.client.get('/mi-seguimiento/'), 'Fortaleza percibida')
        self.assertEqual(self.client.get(url,seleccion).status_code,403)
