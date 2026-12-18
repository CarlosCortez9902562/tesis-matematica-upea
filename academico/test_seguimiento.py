from io import BytesIO
import time

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import include, path, reverse
from openpyxl import load_workbook

from .demo_matematica import (
    confirmar_demo, crear_excel_demo, preparar_inscripciones_demo, previsualizar_demo,
)
from .models import Curso, Estudiante, GestionAcademica, Inscripcion, RegistroDemoMatematica


urlpatterns = [
    path("seguimiento/", include("academico.seguimiento", namespace="seguimiento")),
    path("admin/", admin.site.urls),
]


@override_settings(MODO_DEMOSTRACION=True, ROOT_URLCONF=__name__)
class SeguimientoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        preparar_inscripciones_demo()
        cls.usuario = get_user_model().objects.create_superuser("demo", "", "clave-prueba")
        cls.gestion = GestionAcademica.objects.get(anio=2026)
        cls.curso = Curso.objects.get(grado=4, paralelo="A")

    def setUp(self):
        self.client.force_login(self.usuario)

    def archivo(self, cambios=None):
        contenido = crear_excel_demo()
        if cambios:
            libro = load_workbook(BytesIO(contenido))
            for celda, valor in cambios.items():
                libro["Notas demo"][celda] = valor
            salida = BytesIO()
            libro.save(salida)
            libro.close()
            contenido = salida.getvalue()
        return SimpleUploadedFile("4A_FICTICIO.xlsx", contenido)

    def previa(self, cambios=None):
        return previsualizar_demo(self.archivo(cambios), self.gestion, self.curso)

    def test_recorrido_desde_descarga_hasta_tablero_y_ficha(self):
        self.assertEqual(self.client.get(reverse("seguimiento:ejemplo")).status_code, 200)
        respuesta = self.client.post(reverse("seguimiento:cargar"), {
            "gestion": self.gestion.pk, "curso": self.curso.pk, "archivo": self.archivo(),
        })
        self.assertContains(respuesta, "Confirmar carga y ver tablero")
        self.assertEqual(RegistroDemoMatematica.objects.count(), 0)
        token = respuesta.context["token"]
        respuesta = self.client.post(reverse("seguimiento:cargar"), {
            "accion": "confirmar", "token": token,
        }, follow=True)
        self.assertContains(respuesta, "Nuevos: 12")
        self.assertEqual(RegistroDemoMatematica.objects.count(), 12)
        self.assertEqual(respuesta.context["conteos"]["pendiente"], 1)
        filas = {fila["inscripcion"].estudiante.codigo: fila for fila in respuesta.context["filas"]}
        self.assertEqual(filas["DEMO-0001"]["riesgo"], filas["DEMO-0002"]["riesgo"])
        self.assertEqual(filas["DEMO-0007"]["registro"].t1, 0)
        self.assertIsNotNone(filas["DEMO-0007"]["riesgo"])
        self.assertIsNone(filas["DEMO-0006"]["riesgo"])
        for codigo, contenido in (("DEMO-0001", "Matemática financiera"), ("DEMO-0002", "Álgebra")):
            fila = filas[codigo]
            self.assertEqual(fila["refuerzos"][0]["nombre"], contenido)
            ficha = self.client.get(reverse("seguimiento:ficha", args=[fila["inscripcion"].pk]))
            self.assertContains(ficha, "Refuerzo sugerido")
            self.assertContains(ficha, contenido)
        self.client.post(reverse("seguimiento:cargar"), {"accion": "confirmar", "token": token})
        self.assertEqual(RegistroDemoMatematica.objects.count(), 12)

    def test_importacion_repetida_conserva_registros_y_fecha(self):
        self.assertEqual(confirmar_demo(self.previa()), (12, 0, 0))
        fechas = list(RegistroDemoMatematica.objects.order_by("pk").values_list("actualizado", flat=True))
        self.assertEqual(confirmar_demo(self.previa()), (0, 0, 12))
        self.assertEqual(fechas, list(RegistroDemoMatematica.objects.order_by("pk").values_list("actualizado", flat=True)))
        self.assertEqual(preparar_inscripciones_demo(), 0)

    def test_rechaza_todo_el_lote_con_codigos_o_notas_invalidas(self):
        for cambios in (
            {"A2": "DEMO-9999"}, {"A2": "EST-REAL"}, {"A3": "DEMO-0001"},
            {"B2": 101}, {"B2": "NaN"}, {"B2": "=40+2"}, {"B2": True},
            {"B2": 58.125}, {"F2": 2}, {"N2": "opción inventada"},
        ):
            with self.subTest(cambios=cambios):
                previa = self.previa(cambios)
                self.assertTrue(previa["incidencias"])
                with self.assertRaises(ValidationError):
                    confirmar_demo(previa)
                self.assertFalse(RegistroDemoMatematica.objects.exists())
        with self.assertRaises(ValidationError):
            previsualizar_demo(SimpleUploadedFile("falso.xlsx", b"texto"), self.gestion, self.curso)

    def test_conflicto_o_cierre_de_gestion_revierte_la_carga_completa(self):
        confirmar_demo(self.previa())
        previa = self.previa({"B2": 61, "B3": 62})
        segundo = RegistroDemoMatematica.objects.get(inscripcion__estudiante__codigo="DEMO-0002")
        segundo.t1 = 70
        segundo.save()
        with self.assertRaises(ValidationError):
            confirmar_demo(previa)
        primero = RegistroDemoMatematica.objects.get(inscripcion__estudiante__codigo="DEMO-0001")
        self.assertEqual(primero.t1, 58)
        previa = self.previa({"B2": 61})
        self.gestion.estado = GestionAcademica.Estado.CERRADA
        self.gestion.save()
        with self.assertRaises(ValidationError):
            confirmar_demo(previa)
        primero.refresh_from_db()
        self.assertEqual(primero.t1, 58)

    def test_permisos_expiracion_y_exclusion_de_estudiantes_reales(self):
        real = Estudiante.objects.create(codigo="REAL-0001")
        inscripcion = Inscripcion.objects.create(estudiante=real, gestion=self.gestion, curso=self.curso)
        self.assertEqual(self.client.get(reverse("seguimiento:ficha", args=[inscripcion.pk])).status_code, 404)
        self.assertEqual(len(self.client.get(reverse("seguimiento:tablero")).context["filas"]), 12)
        self.client.post(reverse("seguimiento:cargar"), {"accion": "confirmar", "token": "inventado"})
        self.assertFalse(RegistroDemoMatematica.objects.exists())
        consulta = get_user_model().objects.create_user("consulta", is_staff=True)
        consulta.user_permissions.add(*Permission.objects.filter(
            content_type__app_label="academico",
            codename__in=("view_inscripcion", "view_registrodemomatematica"),
        ))
        self.client.force_login(consulta)
        self.assertEqual(self.client.get(reverse("seguimiento:tablero")).status_code, 200)
        self.assertEqual(self.client.post(reverse("seguimiento:cargar"), {}).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(reverse("seguimiento:tablero")).status_code, 302)
        self.client.force_login(self.usuario)
        with self.settings(MODO_DEMOSTRACION=False):
            self.assertEqual(self.client.get(reverse("seguimiento:tablero")).status_code, 404)

    def test_filtros_y_modelo_ausente(self):
        confirmar_demo(self.previa())
        respuesta = self.client.get(reverse("seguimiento:tablero"), {
            "gestion": self.gestion.pk, "curso": self.curso.pk, "estado": "pendiente",
        })
        self.assertEqual(len(respuesta.context["filas"]), 1)
        with self.settings(MODELO_ANUAL_DEMO_RUTA="inexistente.json"):
            respuesta = self.client.get(reverse("seguimiento:tablero"))
            self.assertEqual(respuesta.context["conteos"]["pendiente"], 12)
            self.assertContains(respuesta, "El modelo de demostración está pendiente")

    def test_vista_previa_expirada_y_confirmacion_sin_csrf(self):
        respuesta = self.client.post(reverse("seguimiento:cargar"), {
            "gestion": self.gestion.pk, "curso": self.curso.pk, "archivo": self.archivo(),
        })
        token = respuesta.context["token"]
        sesion = self.client.session
        pendientes = sesion["cargas_demo"]
        pendientes[token]["creada"] = time.time() - 1801
        sesion["cargas_demo"] = pendientes
        sesion.save()
        respuesta = self.client.post(reverse("seguimiento:cargar"), {
            "accion": "confirmar", "token": token,
        }, follow=True)
        self.assertContains(respuesta, "La vista previa venció")
        self.assertFalse(RegistroDemoMatematica.objects.exists())
        con_csrf = Client(enforce_csrf_checks=True)
        con_csrf.force_login(self.usuario)
        self.assertEqual(con_csrf.post(reverse("seguimiento:cargar"), {
            "accion": "confirmar", "token": token,
        }).status_code, 403)
