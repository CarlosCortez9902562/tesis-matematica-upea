import json
import subprocess
import sys
from pathlib import Path

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from scripts.modelo_anual_demo import RUTA_MODELO, ajustar_demo, cargar_modelo


class PrediccionAnualDemoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        usuario = get_user_model()
        cls.consulta = usuario.objects.create_user(username="consulta_demo", is_staff=True)
        cls.consulta.user_permissions.add(Permission.objects.get(
            content_type__app_label="academico", codename="view_inscripcion",
        ))
        cls.sin_permiso = usuario.objects.create_user(username="sin_consulta_demo", is_staff=True)

    def setUp(self):
        self.url = reverse("admin:academico_inscripcion_prediccion_anual_demo")
        self.client.force_login(self.consulta)

    def test_modelo_guardado_reproduce_el_ajuste_y_la_probabilidad_del_script(self):
        self.assertEqual(cargar_modelo(), ajustar_demo())
        listado = self.client.get(reverse("admin:academico_inscripcion_changelist"))
        self.assertContains(listado, self.url)
        self.assertContains(self.client.get(self.url), "Demostración técnica con datos ficticios")

        for nota, mensaje in ((0, "Alcanza el corte"), (40, "Alcanza el corte"), (100, "Por debajo del corte")):
            with self.subTest(nota=nota):
                cli = subprocess.run(
                    [sys.executable, "-m", "scripts.modelo_anual_demo", "predecir", "--t1", str(nota)],
                    cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, check=True,
                )
                with CaptureQueriesContext(connection) as consultas:
                    respuesta = self.client.post(self.url, {"t1": nota})
                self.assertContains(respuesta, mensaje)
                prediccion = respuesta.context["prediccion"]
                esperada = json.loads(cli.stdout)
                self.assertEqual(prediccion["probabilidad"], esperada["probabilidad"])
                self.assertEqual(prediccion["alcanza_corte"], esperada["alcanza_corte"])
                self.assertTrue(all(q["sql"].lstrip().upper().startswith("SELECT") for q in consultas))

    def test_rechaza_entrada_invalida_y_requiere_permiso(self):
        for nota in (-1, 101, "texto", "NaN"):
            respuesta = self.client.post(self.url, {"t1": nota})
            self.assertEqual(respuesta.status_code, 200)
            self.assertIn("t1", respuesta.context["form"].errors)
            self.assertIsNone(respuesta.context["prediccion"])
        self.client.force_login(self.sin_permiso)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.client.post(self.url, {"t1": 40}).status_code, 403)

    def test_muestra_prediccion_pendiente_sin_modelo(self):
        with self.settings(MODELO_ANUAL_DEMO_RUTA=RUTA_MODELO.with_name("modelo_inexistente.json")):
            self.assertContains(self.client.get(self.url), "Predicción pendiente")
            respuesta = self.client.post(self.url, {"t1": 0})
            self.assertContains(respuesta, "Predicción pendiente")
            self.assertIsNone(respuesta.context["prediccion"])
