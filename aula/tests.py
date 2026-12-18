import unittest

from django.apps import apps

if not apps.is_installed("aula"):
    raise unittest.SkipTest("Usar --settings=config.aula_test para Aula")
import json
from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from openpyxl import Workbook, load_workbook

from cuentas.models import Usuario
from historial.models import Alumno, AsignacionDocente, RegistroAnual, UnidadEducativa

from .excel import leer, plantilla
from .models import Actividad, Cambio, Evidencia, Lote, Pronostico, Version
from .ordinal import clase, huella, probabilidades, valido
from .servicios import activar


class Circuito(TestCase):
    @classmethod
    def setUpTestData(cls):
        u = UnidadEducativa.objects.create(
            codigo="MUESTRA", nombre="Ficticia", es_demostracion=True
        )

        def usuario(nombre, rol, a=None):
            return Usuario.objects.create(
                username=nombre, perfil=rol, unidad=u, alumno=a
            )

        def fila(n):
            a = Alumno.objects.create(colegio=u, codigo=f"S{n}")
            return RegistroAnual.objects.create(
                alumno=a, gestion=2026, grado=n, paralelo="A", situacion="NUEVO"
            )

        cls.r = fila(4)
        cls.otro = fila(5)
        cls.c = cls.r.curso_unidad
        cls.admin = usuario("admin", "ADMIN")
        cls.d = usuario("doc", "DOCENTE")
        cls.e = usuario("alumno", "ESTUDIANTE", cls.r.alumno)
        cls.e2 = usuario("otro", "ESTUDIANTE", cls.otro.alumno)
        datos = json.loads(
            (Path(settings.BASE_DIR) / "aula" / "modelo_demo.json").read_text()
        )
        cls.v = Version.objects.create(unidad=u, datos=datos, huella=huella(datos))

    def setUp(self):
        self.f = f"/ficha/{self.r.pk}/"
        self.url = f"/curso/{self.c.pk}/"
        self.login(self.admin)
        self.client.post(
            "/gestion/?form=asignar",
            {"docente": self.d.pk, "curso": self.c.pk, "activa": 1},
        )
        self.assertTrue(
            AsignacionDocente.objects.filter(curso=self.c, activa=True).exists()
        )
        self.login(self.d)

    def login(self, u):
        self.client.force_login(u)

    def nota(self, x, **extra):
        return self.client.post(self.f, dict(op="nota", t1=x, **extra))

    def subir(self, libro):
        a = BytesIO()
        libro.save(a)
        return self.client.post(
            self.url, {"libro": SimpleUploadedFile("ejemplo.xlsx", a.getvalue())}
        )

    def test_fin_a_fin(self):
        self.login(self.admin)
        self.assertEqual(
            self.client.post(
                "/gestion/", {"version": self.v.pk, "habilitar": "si"}
            ).status_code,
            302,
        )
        self.login(self.d)
        self.assertEqual(self.nota("48,25").status_code, 302)
        p = Pronostico.objects.get()
        self.assertEqual(p.version, self.v)
        self.assertEqual(len(p.probabilidades), 4)
        self.assertAlmostEqual(sum(p.probabilidades), 1)
        self.assertContains(self.client.get(self.f), self.v.datos["version"])
        self.client.post(
            self.f,
            dict(
                op="evidencia",
                tema="Ecuaciones de primer grado",
                detalle="Dificultad con el signo",
            ),
        )
        self.client.post(
            self.f,
            dict(
                op="tarea",
                evidencia=Evidencia.objects.get().pk,
                decision="Revisar signos",
                ejercicio="Resuelve x+1=3",
            ),
        )
        t = Actividad.objects.get()
        self.assertEqual(t.estado, "Por resolver")
        self.login(self.e)
        self.client.post(f"/practica/{t.pk}/", {"respuesta": "x=2"})
        self.assertEqual(
            self.client.post(f"/practica/{t.pk}/", {"respuesta": "otro"}).status_code,
            403,
        )
        self.login(self.d)
        self.assertContains(self.client.get(self.url), "Por devolver")
        self.client.post(
            self.f, dict(op="revisar", tarea=t.pk, devolucion="Bien hecho")
        )
        self.login(self.e)
        self.assertContains(self.client.get(f"/practica/{t.pk}/"), "Bien hecho")
        t.refresh_from_db()
        self.assertEqual(t.estado, "Cerrado")

    def test_aislamiento(self):
        self.assertEqual(self.client.get("/gestion/").status_code, 403)
        self.assertEqual(
            self.client.get(f"/curso/{self.otro.curso_unidad_id}/?xlsx=1").status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                f"/ficha/{self.otro.pk}/", dict(op="nota", t1=77)
            ).status_code,
            404,
        )
        self.client.post(
            self.f,
            dict(
                op="tarea",
                tema="Ecuaciones de primer grado",
                decision="Diagnóstico",
                ejercicio="x+3=9",
            ),
        )
        t = Actividad.objects.get()
        self.assertIsNone(t.evidencia)
        self.login(self.e2)
        self.assertEqual(self.client.get(self.f).status_code, 403)
        self.assertEqual(self.client.get(f"/practica/{t.pk}/").status_code, 404)
        self.assertEqual(
            self.client.post(f"/practica/{t.pk}/", dict(respuesta="x")).status_code, 404
        )

    def test_correccion(self):
        self.assertContains(self.client.get(self.f), "Falta registrar T1")
        self.nota(0)
        self.assertFalse(Pronostico.objects.exists())
        activar(self.v, self.admin)
        self.nota(64)
        self.assertEqual(Cambio.objects.count(), 1)
        self.nota(64, motivo="Acta")
        self.assertEqual(Cambio.objects.count(), 2)
        self.assertEqual(Pronostico.objects.count(), 2)
        self.nota(64, t2="85")
        self.assertContains(self.client.get(self.f), "T2 observado · DP")
        self.assertEqual(Pronostico.objects.count(), 2)
        activar(self.v, self.admin, False)
        respuesta = self.client.get(self.f)
        self.assertIsNone(respuesta.context["r"].pred)

    def test_excel(self):
        w = load_workbook(BytesIO(plantilla(self.c)))
        w.active["B5"] = 73
        self.subir(w)
        lote = Lote.objects.get()
        self.assertFalse(Cambio.objects.exists())
        self.client.post(self.url, {"lote": lote.pk})
        self.assertEqual(Cambio.objects.count(), 1)
        self.client.post(self.url, {"lote": lote.pk})
        self.assertContains(self.subir(w), "ya fue confirmado")
        self.assertEqual(Cambio.objects.count(), 1)

    def test_excel_erroneo(self):
        for val in [None, 101, -1, "a", "=1+1"]:
            w = load_workbook(BytesIO(plantilla(self.c)))
            w.active["B5"] = val
            self.subir(w)
        self.assertFalse(Lote.objects.filter(estado="En revisión").exists())
        w.active["B5"] = 58
        w.active.append(["S4", 71])
        self.assertContains(self.subir(w), "Código repetido")
        w.active["C2"] = 5
        self.assertContains(self.subir(w), "no coincide")

    def test_previa_vencida(self):
        w = load_workbook(BytesIO(plantilla(self.c)))
        w.active["B5"] = 73
        self.subir(w)
        self.nota(74)
        self.assertContains(
            self.client.post(self.url, {"lote": Lote.objects.get().pk}), "cambiaron"
        )
        self.r.refresh_from_db()
        self.assertEqual(self.r.t1, 74)

    def test_cz(self):
        w = Workbook()
        h = w.active
        h.title = "CZ 4ºA"
        for cell, v in {
            "W2": 2026,
            "V5": "MATEMÁTICA",
            "X9": "A",
            "J13": "1ER TRIMESTRE",
            "L14": "NOTA",
            "M13": "2do TRIMESTRE",
            "O14": "NOTA",
            "S14": "Código interno",
            "S16": "S4",
            "L16": 54,
            "O16": 79,
        }.items():
            h[cell] = v
        self.subir(w)
        l = Lote.objects.get()
        self.assertFalse(l.errores)
        self.assertEqual(l.filas[0]["t2"], 79)

    def test_escala(self):
        self.assertEqual(
            [clase(v) for v in (0, 50, 50.99, 51, 68, 68.99, 69, 84, 84.99, 85, 100)],
            [0, 0, 0, 1, 1, 1, 2, 2, 2, 3, 3],
        )
        for x in [-1, 100.1, "nan", "", None, 84.999]:
            with self.assertRaises(ValueError):
                clase(x)

    def test_modelo(self):
        self.assertTrue(valido(self.v))
        for x in range(101):
            p = probabilidades(self.v.datos, x)
            self.assertAlmostEqual(sum(p), 1)
            self.assertTrue(min(p) >= 0)
        self.v.datos["beta"] = 100
        self.assertFalse(valido(self.v))

    def test_cuentas_y_gestion(self):
        self.login(self.admin)
        self.assertContains(self.client.get("/gestion/"), "Modelos por unidad")
        resp = self.client.post(
            "/gestion/?form=persona",
            dict(curso=self.c.pk, rol="ESTUDIANTE", codigo="Q4"),
        )
        self.assertContains(resp, "Acceso temporal")
        self.assertEqual(self.c.inscripciones.count(), 2)
        self.client.post(
            "/gestion/?form=asignar",
            {"docente": self.d.pk, "curso": self.c.pk, "activa": 0},
        )
        self.login(self.d)
        self.assertEqual(self.client.get(self.f).status_code, 404)

    def test_sin_t1_y_actividad_ajena(self):
        activar(self.v, self.admin)
        self.assertFalse(Pronostico.objects.exists())
        self.nota(51, t2=69)
        self.assertFalse(Pronostico.objects.exists())
        e = Evidencia.objects.create(
            registro=self.otro,
            docente=self.d,
            tema="Ecuaciones de primer grado",
            detalle="Registro de otro curso",
        )
        self.assertEqual(
            self.client.post(
                self.f,
                dict(
                    op="tarea", evidencia=e.pk, decision="Refuerzo", ejercicio="x+2=5"
                ),
            ).status_code,
            404,
        )

    def test_institucionales(self):
        for y, h, j in [(2024, "CENTRALIZADOR", 15), (2025, "BOLETIN", 16)]:
            w = Workbook()
            s = w.active
            s.title = h
            for celda, valor in {
                "A1": "Matemática",
                "A2": "Gestión",
                "B2": y,
                "A3": "Grado",
                "B3": 4,
                "A4": "Paralelo",
                "B4": "A",
                "A5": "Código interno",
                "L5": "T1",
                "A6": "S4",
                "L6": 50,
            }.items():
                s[celda] = valor
            for col, txt in zip(
                [j, 18 if y == 2024 else 20, 20 if y == 2024 else 23],
                ["T2", "T3", "Anual"],
            ):
                s.cell(5, col, txt)
            s.cell(6, j, 69)
            r = RegistroAnual.objects.create(
                alumno=self.r.alumno,
                gestion=y,
                grado=4,
                paralelo="A",
                situacion="CONTINUA",
            )
            a = BytesIO()
            w.save(a)
            filas, errores = leer(a.getvalue(), r.curso_unidad)
            self.assertFalse(errores)
            self.assertEqual(filas, [(6, "S4", 50, 69)])

    def test_acceso_director_heredado(self):
        director = Usuario.objects.create(username="legado", perfil="DIRECTOR")
        self.login(director)
        self.assertEqual(self.client.get("/").status_code, 403)
        self.assertEqual(self.client.get("/gestion/").status_code, 403)
        self.assertEqual(self.client.get("/practica/").status_code, 403)

    def test_rol_y_contrasena(self):
        self.d.cambiar_clave = True
        self.d.set_password("ClaveDemo-91")
        self.d.save()
        self.login(self.d)
        self.assertRedirects(self.client.get("/"), "/acceso/cambiar-clave/")
        resp = self.client.post(
            "/acceso/cambiar-clave/",
            dict(
                old_password="ClaveDemo-91",
                new_password1="Ensayo-6473!",
                new_password2="Ensayo-6473!",
            ),
        )
        self.assertRedirects(resp, "/")
        self.d.refresh_from_db()
        self.assertFalse(self.d.cambiar_clave)
