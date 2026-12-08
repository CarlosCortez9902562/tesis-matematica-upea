from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.contrib.admin.models import ADDITION, CHANGE, LogEntry
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse

from .models import Curso, Estudiante, GestionAcademica, Inscripcion
from .services import cerrar_gestion, inscribir_estudiante, reabrir_gestion


class GestionAcademicaServiciosTests(TestCase):
    def setUp(self):
        self.usuario = get_user_model().objects.create_user(
            username="usuario_prueba",
        )
        self.gestion = GestionAcademica.objects.create(anio=2027)

    def asignar_permisos(self, *codigos):
        permisos = Permission.objects.filter(
            content_type__app_label="academico",
            content_type__model="gestionacademica",
            codename__in=codigos,
        )
        self.assertEqual(permisos.count(), len(codigos))
        self.usuario.user_permissions.set(permisos)

        # Obtener una instancia nueva evita reutilizar permisos en caché.
        self.usuario = get_user_model().objects.get(pk=self.usuario.pk)

    def test_usuario_autorizado_cierra_y_reabre(self):
        self.asignar_permisos(
            "change_gestionacademica",
            "cerrar_gestionacademica",
            "reabrir_gestionacademica",
        )

        _, cambio = cerrar_gestion(
            usuario=self.usuario,
            gestion_id=self.gestion.pk,
        )
        self.gestion.refresh_from_db()
        self.assertTrue(cambio)
        self.assertEqual(
            self.gestion.estado,
            GestionAcademica.Estado.CERRADA,
        )

        _, cambio = reabrir_gestion(
            usuario=self.usuario,
            gestion_id=self.gestion.pk,
        )
        self.gestion.refresh_from_db()
        self.assertTrue(cambio)
        self.assertEqual(
            self.gestion.estado,
            GestionAcademica.Estado.ABIERTA,
        )

    def test_cierre_exige_ambos_permisos(self):
        combinaciones = [
            (),
            ("change_gestionacademica",),
            ("cerrar_gestionacademica",),
        ]

        for codigos in combinaciones:
            with self.subTest(permisos=codigos):
                self.asignar_permisos(*codigos)

                with self.assertRaises(PermissionDenied):
                    cerrar_gestion(
                        usuario=self.usuario,
                        gestion_id=self.gestion.pk,
                    )

                self.gestion.refresh_from_db()
                self.assertEqual(
                    self.gestion.estado,
                    GestionAcademica.Estado.ABIERTA,
                )

    def test_permiso_de_cierre_no_permite_reabrir(self):
        self.gestion.estado = GestionAcademica.Estado.CERRADA
        self.gestion.save(update_fields=["estado"])
        self.asignar_permisos(
            "change_gestionacademica",
            "cerrar_gestionacademica",
        )

        with self.assertRaises(PermissionDenied):
            reabrir_gestion(
                usuario=self.usuario,
                gestion_id=self.gestion.pk,
            )

        self.gestion.refresh_from_db()
        self.assertEqual(
            self.gestion.estado,
            GestionAcademica.Estado.CERRADA,
        )

    def test_usuario_inactivo_no_puede_cerrar(self):
        self.asignar_permisos(
            "change_gestionacademica",
            "cerrar_gestionacademica",
        )
        self.usuario.is_active = False
        self.usuario.save(update_fields=["is_active"])

        with self.assertRaises(PermissionDenied):
            cerrar_gestion(
                usuario=self.usuario,
                gestion_id=self.gestion.pk,
            )

        self.gestion.refresh_from_db()
        self.assertEqual(
            self.gestion.estado,
            GestionAcademica.Estado.ABIERTA,
        )

    def test_repetir_cierre_no_produce_otro_cambio(self):
        self.asignar_permisos(
            "change_gestionacademica",
            "cerrar_gestionacademica",
        )

        cerrar_gestion(
            usuario=self.usuario,
            gestion_id=self.gestion.pk,
        )
        _, cambio = cerrar_gestion(
            usuario=self.usuario,
            gestion_id=self.gestion.pk,
        )

        self.assertFalse(cambio)
        self.gestion.refresh_from_db()
        self.assertEqual(
            self.gestion.estado,
            GestionAcademica.Estado.CERRADA,
        )

class GestionAcademicaAdminTests(TestCase):
    def setUp(self):
        self.usuario = get_user_model().objects.create_user(
            username="operador_prueba",
            is_staff=True,
        )
        self.gestion = GestionAcademica.objects.create(anio=2027)

        self.tipo = ContentType.objects.get_for_model(
            GestionAcademica
        )
        self.url_lista = reverse(
            "admin:academico_gestionacademica_changelist"
        )
        self.url_edicion = reverse(
            "admin:academico_gestionacademica_change",
            args=[self.gestion.pk],
        )

        self.asignar_permisos(
            "view_gestionacademica",
            "change_gestionacademica",
        )
        self.client.force_login(self.usuario)

    def asignar_permisos(self, *codigos):
        permisos = Permission.objects.filter(
            content_type=self.tipo,
            codename__in=codigos,
        )
        self.assertEqual(permisos.count(), len(codigos))
        self.usuario.user_permissions.set(permisos)

    def ejecutar_accion(self, nombre):
        return self.client.post(
            self.url_lista,
            {
                "action": nombre,
                "_selected_action": str(self.gestion.pk),
                "index": "0",
            },
        )

    def historial(self):
        return LogEntry.objects.filter(
            content_type=self.tipo,
            object_id=str(self.gestion.pk),
            action_flag=CHANGE,
        ).order_by("pk")

    def test_acciones_autorizadas_registran_historial(self):
        self.asignar_permisos(
            "view_gestionacademica",
            "change_gestionacademica",
            "cerrar_gestionacademica",
            "reabrir_gestionacademica",
        )

        respuesta = self.ejecutar_accion("cerrar_seleccionadas")
        self.assertEqual(respuesta.status_code, 302)
        self.gestion.refresh_from_db()
        self.assertEqual(
            self.gestion.estado,
            GestionAcademica.Estado.CERRADA,
        )

        respuesta = self.ejecutar_accion("reabrir_seleccionadas")
        self.assertEqual(respuesta.status_code, 302)
        self.gestion.refresh_from_db()
        self.assertEqual(
            self.gestion.estado,
            GestionAcademica.Estado.ABIERTA,
        )

        registros = list(self.historial())
        self.assertEqual(len(registros), 2)
        self.assertTrue(
            all(
                registro.user_id == self.usuario.pk
                for registro in registros
            )
        )
        self.assertEqual(
            registros[0].change_message,
            "Estado cambiado de Abierta a Cerrada.",
        )
        self.assertEqual(
            registros[1].change_message,
            "Estado cambiado de Cerrada a Abierta.",
        )

    def test_sin_permiso_no_puede_forzar_acciones(self):
        casos = [
            ("cerrar_seleccionadas", GestionAcademica.Estado.ABIERTA),
            ("reabrir_seleccionadas", GestionAcademica.Estado.CERRADA),
        ]

        for accion, estado_inicial in casos:
            with self.subTest(accion=accion):
                self.gestion.estado = estado_inicial
                self.gestion.save(update_fields=["estado"])

                respuesta = self.ejecutar_accion(accion)
                self.assertEqual(respuesta.status_code, 200)

                self.gestion.refresh_from_db()
                self.assertEqual(
                    self.gestion.estado,
                    estado_inicial,
                )
                self.assertFalse(self.historial().exists())

    def test_repetir_cierre_no_duplica_historial(self):
        self.asignar_permisos(
            "view_gestionacademica",
            "change_gestionacademica",
            "cerrar_gestionacademica",
        )

        for _ in range(2):
            respuesta = self.ejecutar_accion("cerrar_seleccionadas")
            self.assertEqual(respuesta.status_code, 302)

        self.gestion.refresh_from_db()
        self.assertEqual(
            self.gestion.estado,
            GestionAcademica.Estado.CERRADA,
        )
        self.assertEqual(self.historial().count(), 1)

    def test_formulario_no_permite_forzar_estado(self):
        respuesta = self.client.get(self.url_edicion)
        self.assertEqual(respuesta.status_code, 200)

        formulario = respuesta.context["adminform"].form
        self.assertNotIn("estado", formulario.fields)

        respuesta = self.client.post(
            self.url_edicion,
            {
                "anio": self.gestion.anio,
                "estado": GestionAcademica.Estado.CERRADA,
                "_save": "Guardar",
            },
        )
        self.assertEqual(respuesta.status_code, 302)

        self.gestion.refresh_from_db()
        self.assertEqual(
            self.gestion.estado,
            GestionAcademica.Estado.ABIERTA,
        )

class CursoTests(TestCase):
    def test_normaliza_paralelo(self):
        curso = Curso.objects.create(grado=5, paralelo=" a ")

        curso.refresh_from_db()

        self.assertEqual(curso.paralelo, "A")
        self.assertEqual(str(curso), "Quinto A")

    def test_rechaza_duplicado_normalizado(self):
        Curso.objects.create(grado=5, paralelo="A")

        with self.assertRaises(ValidationError):
            Curso.objects.create(grado=5, paralelo=" a ")

        self.assertEqual(Curso.objects.count(), 1)

    def test_permite_combinaciones_distintas(self):
        Curso.objects.create(grado=5, paralelo="A")
        Curso.objects.create(grado=5, paralelo="B")
        Curso.objects.create(grado=6, paralelo="A")

        self.assertEqual(Curso.objects.count(), 3)

    def test_rechaza_grados_fuera_del_rango(self):
        for grado in (0, 7):
            with self.subTest(grado=grado):
                with self.assertRaises(ValidationError):
                    Curso.objects.create(grado=grado, paralelo="A")

        self.assertEqual(Curso.objects.count(), 0)

    def test_rechaza_paralelo_vacio_o_solo_espacios(self):
        for paralelo in ("", "   "):
            with self.subTest(paralelo=repr(paralelo)):
                with self.assertRaises(ValidationError):
                    Curso.objects.create(grado=5, paralelo=paralelo)

        self.assertEqual(Curso.objects.count(), 0)

class EstudianteTests(TestCase):
    def test_normaliza_codigo_y_activo_por_defecto(self):
        estudiante = Estudiante.objects.create(codigo=" est-001 ")

        estudiante.refresh_from_db()

        self.assertEqual(estudiante.codigo, "EST-001")
        self.assertEqual(str(estudiante), "EST-001")
        self.assertTrue(estudiante.activo)

    def test_rechaza_codigo_duplicado_normalizado(self):
        Estudiante.objects.create(codigo="EST-001")

        with self.assertRaises(ValidationError):
            Estudiante.objects.create(codigo=" est-001 ")

        self.assertEqual(Estudiante.objects.count(), 1)

    def test_rechaza_codigo_vacio_o_solo_espacios(self):
        for codigo in ("", "   "):
            with self.subTest(codigo=repr(codigo)):
                with self.assertRaises(ValidationError):
                    Estudiante.objects.create(codigo=codigo)

        self.assertEqual(Estudiante.objects.count(), 0)

    def test_rechaza_codigo_demasiado_largo(self):
        with self.assertRaises(ValidationError):
            Estudiante.objects.create(codigo="A" * 31)

        self.assertEqual(Estudiante.objects.count(), 0)

    def test_desactiva_sin_eliminar_registro(self):
        estudiante = Estudiante.objects.create(codigo="EST-001")
        identificador = estudiante.pk

        estudiante.activo = False
        estudiante.save()
        estudiante.refresh_from_db()

        self.assertFalse(estudiante.activo)
        self.assertEqual(estudiante.pk, identificador)
        self.assertEqual(estudiante.codigo, "EST-001")
        self.assertEqual(Estudiante.objects.count(), 1)

class EstudianteAdminTests(TestCase):
    def setUp(self):
        self.usuario = get_user_model().objects.create_user(
            username="operador_estudiantes",
            is_staff=True,
        )
        tipo = ContentType.objects.get_for_model(Estudiante)
        permisos = Permission.objects.filter(
            content_type=tipo,
            codename__in=[
                "view_estudiante",
                "add_estudiante",
                "change_estudiante",
                "delete_estudiante",
            ],
        )
        self.assertEqual(permisos.count(), 4)
        self.usuario.user_permissions.set(permisos)
        self.client.force_login(self.usuario)

        self.estudiante = Estudiante.objects.create(
            codigo="EST-001",
        )
        self.url_creacion = reverse(
            "admin:academico_estudiante_add"
        )
        self.url_edicion = reverse(
            "admin:academico_estudiante_change",
            args=[self.estudiante.pk],
        )
        self.url_eliminacion = reverse(
            "admin:academico_estudiante_delete",
            args=[self.estudiante.pk],
        )

    def test_permite_codigo_al_crear(self):
        respuesta = self.client.get(self.url_creacion)
        self.assertEqual(respuesta.status_code, 200)

        formulario = respuesta.context["adminform"].form
        self.assertIn("codigo", formulario.fields)

        respuesta = self.client.post(
            self.url_creacion,
            {
                "codigo": " est-002 ",
                "activo": "on",
                "_save": "Guardar",
            },
        )
        self.assertEqual(respuesta.status_code, 302)

        estudiante = Estudiante.objects.get(codigo="EST-002")
        self.assertTrue(estudiante.activo)
        self.assertEqual(Estudiante.objects.count(), 2)

    def test_impide_cambiar_codigo_pero_permite_desactivar(self):
        respuesta = self.client.get(self.url_edicion)
        self.assertEqual(respuesta.status_code, 200)

        formulario = respuesta.context["adminform"].form
        self.assertNotIn("codigo", formulario.fields)
        self.assertIn("activo", formulario.fields)

        # Intentamos enviar un código distinto deliberadamente.
        # Omitir "activo" equivale a desmarcar la casilla.
        respuesta = self.client.post(
            self.url_edicion,
            {
                "codigo": "EST-999",
                "_save": "Guardar",
            },
        )
        self.assertEqual(respuesta.status_code, 302)

        self.estudiante.refresh_from_db()
        self.assertEqual(self.estudiante.codigo, "EST-001")
        self.assertFalse(self.estudiante.activo)
        self.assertFalse(
            Estudiante.objects.filter(codigo="EST-999").exists()
        )
        self.assertEqual(Estudiante.objects.count(), 1)

    def test_impide_eliminar_incluso_con_permiso(self):
        respuesta = self.client.post(
            self.url_eliminacion,
            {"post": "yes"},
        )
        self.assertEqual(respuesta.status_code, 403)
        self.assertTrue(
            Estudiante.objects.filter(
                pk=self.estudiante.pk
            ).exists()
        )

class InscripcionServiciosTests(TestCase):
    def setUp(self):
        self.usuario = get_user_model().objects.create_user(
            username="operador_inscripciones",
        )
        permiso = Permission.objects.get(
            content_type__app_label="academico",
            content_type__model="inscripcion",
            codename="add_inscripcion",
        )
        self.usuario.user_permissions.add(permiso)

        self.gestion = GestionAcademica.objects.create(anio=2027)
        self.estudiante = Estudiante.objects.create(codigo="EST-001")
        self.curso = Curso.objects.create(grado=5, paralelo="A")

    def inscribir(self, **cambios):
        datos = {
            "usuario": self.usuario,
            "estudiante_id": self.estudiante.pk,
            "gestion_id": self.gestion.pk,
            "curso_id": self.curso.pk,
        }
        datos.update(cambios)
        return inscribir_estudiante(**datos)

    def test_registra_inscripcion_valida(self):
        inscripcion = self.inscribir()
        inscripcion.refresh_from_db()

        self.assertEqual(inscripcion.estudiante_id, self.estudiante.pk)
        self.assertEqual(inscripcion.gestion_id, self.gestion.pk)
        self.assertEqual(inscripcion.curso_id, self.curso.pk)
        self.assertEqual(Inscripcion.objects.count(), 1)

    def test_rechaza_usuario_sin_permiso(self):
        usuario = get_user_model().objects.create_user(
            username="sin_permiso_inscripcion",
        )

        with self.assertRaises(PermissionDenied):
            self.inscribir(usuario=usuario)

        self.assertEqual(Inscripcion.objects.count(), 0)

    def test_rechaza_usuario_inactivo(self):
        self.usuario.is_active = False
        self.usuario.save(update_fields=["is_active"])

        with self.assertRaises(PermissionDenied):
            self.inscribir()

        self.assertEqual(Inscripcion.objects.count(), 0)

    def test_rechaza_gestion_cerrada(self):
        self.gestion.estado = GestionAcademica.Estado.CERRADA
        self.gestion.save(update_fields=["estado"])

        with self.assertRaises(ValidationError) as error:
            self.inscribir()

        self.assertIn("gestion", error.exception.message_dict)
        self.assertEqual(Inscripcion.objects.count(), 0)

    def test_rechaza_estudiante_inactivo(self):
        self.estudiante.activo = False
        self.estudiante.save(update_fields=["activo"])

        with self.assertRaises(ValidationError) as error:
            self.inscribir()

        self.assertIn("estudiante", error.exception.message_dict)
        self.assertEqual(Inscripcion.objects.count(), 0)

    def test_rechaza_duplicado_incluso_en_otro_curso(self):
        original = self.inscribir()
        otro_curso = Curso.objects.create(grado=5, paralelo="B")

        for curso in (self.curso, otro_curso):
            with self.subTest(curso=str(curso)):
                with self.assertRaises(ValidationError):
                    self.inscribir(curso_id=curso.pk)

        original.refresh_from_db()
        self.assertEqual(original.curso_id, self.curso.pk)
        self.assertEqual(Inscripcion.objects.count(), 1)

    def test_permite_mismo_estudiante_en_otra_gestion(self):
        original = self.inscribir()
        otra_gestion = GestionAcademica.objects.create(anio=2028)
        otro_curso = Curso.objects.create(grado=6, paralelo="A")

        nueva = self.inscribir(
            gestion_id=otra_gestion.pk,
            curso_id=otro_curso.pk,
        )

        original.refresh_from_db()
        self.assertNotEqual(original.pk, nueva.pk)
        self.assertEqual(original.gestion_id, self.gestion.pk)
        self.assertEqual(original.curso_id, self.curso.pk)
        self.assertEqual(nueva.gestion_id, otra_gestion.pk)
        self.assertEqual(nueva.curso_id, otro_curso.pk)
        self.assertEqual(Inscripcion.objects.count(), 2)

    def test_rechaza_curso_inexistente(self):
        curso_temporal = Curso.objects.create(grado=1, paralelo="Z")
        identificador = curso_temporal.pk
        curso_temporal.delete()

        with self.assertRaises(ValidationError) as error:
            self.inscribir(curso_id=identificador)

        self.assertIn("curso", error.exception.message_dict)
        self.assertEqual(Inscripcion.objects.count(), 0)

class InscripcionAdminTests(TestCase):
    def setUp(self):
        self.usuario = get_user_model().objects.create_user(
            username="admin_inscripciones_prueba",
            is_staff=True,
        )
        self.tipo = ContentType.objects.get_for_model(Inscripcion)
        permisos = Permission.objects.filter(
            content_type=self.tipo,
            codename__in=[
                "view_inscripcion",
                "add_inscripcion",
                "change_inscripcion",
                "delete_inscripcion",
            ],
        )
        self.assertEqual(permisos.count(), 4)
        self.usuario.user_permissions.set(permisos)
        self.client.force_login(self.usuario)

        self.gestion = GestionAcademica.objects.create(anio=2027)
        self.estudiante = Estudiante.objects.create(codigo="EST-001")
        self.curso = Curso.objects.create(grado=5, paralelo="A")
        self.url_creacion = reverse(
            "admin:academico_inscripcion_add"
        )

    def enviar_formulario(self, **cambios):
        datos = {
            "estudiante": str(self.estudiante.pk),
            "gestion": str(self.gestion.pk),
            "curso": str(self.curso.pk),
            "_save": "Guardar",
        }
        datos.update(cambios)
        return self.client.post(self.url_creacion, datos)

    def crear_inscripcion(self):
        return inscribir_estudiante(
            usuario=self.usuario,
            estudiante_id=self.estudiante.pk,
            gestion_id=self.gestion.pk,
            curso_id=self.curso.pk,
        )

    def test_creacion_valida_registra_historial(self):
        respuesta = self.enviar_formulario()
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(Inscripcion.objects.count(), 1)

        inscripcion = Inscripcion.objects.get()
        self.assertEqual(inscripcion.estudiante_id, self.estudiante.pk)
        self.assertEqual(inscripcion.gestion_id, self.gestion.pk)
        self.assertEqual(inscripcion.curso_id, self.curso.pk)

        registros = LogEntry.objects.filter(
            content_type=self.tipo,
            object_id=str(inscripcion.pk),
            action_flag=ADDITION,
        )
        self.assertEqual(registros.count(), 1)
        self.assertEqual(registros.get().user_id, self.usuario.pk)

    def test_gestion_cerrada_muestra_error(self):
        self.gestion.estado = GestionAcademica.Estado.CERRADA
        self.gestion.save(update_fields=["estado"])

        respuesta = self.enviar_formulario()
        self.assertEqual(respuesta.status_code, 200)

        formulario = respuesta.context["adminform"].form
        self.assertIn("gestion", formulario.errors)
        self.assertEqual(Inscripcion.objects.count(), 0)

    def test_estudiante_inactivo_muestra_error(self):
        self.estudiante.activo = False
        self.estudiante.save(update_fields=["activo"])

        respuesta = self.enviar_formulario()
        self.assertEqual(respuesta.status_code, 200)

        formulario = respuesta.context["adminform"].form
        self.assertIn("estudiante", formulario.errors)
        self.assertEqual(Inscripcion.objects.count(), 0)

    def test_duplicado_muestra_error_sin_cambiar_curso(self):
        original = self.crear_inscripcion()
        otro_curso = Curso.objects.create(grado=5, paralelo="B")

        respuesta = self.enviar_formulario(
            curso=str(otro_curso.pk),
        )
        self.assertEqual(respuesta.status_code, 200)

        formulario = respuesta.context["adminform"].form
        self.assertTrue(formulario.non_field_errors())

        original.refresh_from_db()
        self.assertEqual(original.curso_id, self.curso.pk)
        self.assertEqual(Inscripcion.objects.count(), 1)

    def test_sin_permiso_no_puede_crear(self):
        usuario = get_user_model().objects.create_user(
            username="sin_permiso_admin_inscripcion",
            is_staff=True,
        )
        self.client.force_login(usuario)

        respuesta = self.enviar_formulario()
        self.assertEqual(respuesta.status_code, 403)
        self.assertEqual(Inscripcion.objects.count(), 0)

    def test_permite_consultar_pero_impide_modificar(self):
        inscripcion = self.crear_inscripcion()
        otro_curso = Curso.objects.create(grado=5, paralelo="B")
        url = reverse(
            "admin:academico_inscripcion_change",
            args=[inscripcion.pk],
        )

        respuesta = self.client.get(url)
        self.assertEqual(respuesta.status_code, 200)

        formulario = respuesta.context["adminform"].form
        for campo in ("estudiante", "gestion", "curso"):
            self.assertNotIn(campo, formulario.fields)

        respuesta = self.client.post(
            url,
            {
                "estudiante": str(self.estudiante.pk),
                "gestion": str(self.gestion.pk),
                "curso": str(otro_curso.pk),
                "_save": "Guardar",
            },
        )
        self.assertEqual(respuesta.status_code, 403)

        inscripcion.refresh_from_db()
        self.assertEqual(inscripcion.estudiante_id, self.estudiante.pk)
        self.assertEqual(inscripcion.gestion_id, self.gestion.pk)
        self.assertEqual(inscripcion.curso_id, self.curso.pk)

    def test_impide_eliminar_incluso_con_permiso(self):
        inscripcion = self.crear_inscripcion()
        url = reverse(
            "admin:academico_inscripcion_delete",
            args=[inscripcion.pk],
        )

        respuesta = self.client.post(url, {"post": "yes"})
        self.assertEqual(respuesta.status_code, 403)
        self.assertTrue(
            Inscripcion.objects.filter(pk=inscripcion.pk).exists()
        )