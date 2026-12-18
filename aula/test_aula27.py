import unittest
from collections import defaultdict
from io import BytesIO
from django.apps import apps

if not apps.is_installed("aula"):
    raise unittest.SkipTest("Usar config.aula_test")
from django.test import TestCase
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from openpyxl import load_workbook
from historial.models import RegistroAnual
from cuentas.models import Usuario
from .models import Calculo, Rectificacion, Puntaje, Version
from .management.commands.cargar_archivo import dudosos
from . import unidades, excel


class Portal(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("iniciar_aula", verbosity=0)
        cls.doc = Usuario.objects.get(username="docente")
        cls.adm = Usuario.objects.get(username="admin")
        cls.est = Usuario.objects.get(username="estudiante")
        cls.r = RegistroAnual.objects.get(alumno=cls.est.alumno)
        cls.c = cls.r.curso_unidad
        cls.f = "/ficha/%s/" % cls.r.pk

    def setUp(self):
        self.client.force_login(self.doc)

    def test_actualizar_corte(self):
        r = self.r
        inicio = set(r.proyecciones.values_list("pk", flat=True))
        self.assertEqual(len(inicio), 3)
        for p in r.proyecciones.all():
            self.assertEqual(p.entradas, [45])
            self.assertAlmostEqual(sum(p.probabilidades), 1)
        self.client.post(self.f, dict(op="nota", t1=45, t2=71))
        self.assertEqual(r.proyecciones.count(), 5)
        self.assertTrue(
            inicio.issubset(set(r.proyecciones.values_list("pk", flat=True)))
        )
        self.assertEqual(r.proyecciones.filter(corte=2, destino="t2").count(), 0)
        self.assertEqual(
            self.client.get(self.f).context["r"].paneles[2]["pronostico"].entradas,
            [45, 71],
        )
        r.refresh_from_db()
        self.assertEqual(r.t2, 71)
        self.assertIsNone(r.anual)
        Version.objects.update(activa=False)
        self.assertContains(self.client.get(self.f), "Predicción no disponible")

    def test_por_tema(self):
        self.client.post(
            self.f,
            dict(
                op="puntaje",
                tema="Ecuaciones lineales",
                fecha="2027-04-21",
                obtenido=0,
                maximo=10,
                peso=100,
            ),
        )
        self.assertEqual(Puntaje.objects.filter(peso=100).count(), 1)
        self.client.post(self.f, dict(op="calcular", regla="Prueba acordada"))
        cal = Calculo.objects.get()
        self.assertEqual(cal.valor, 0)
        self.r.refresh_from_db()
        self.assertEqual(self.r.t1, 45)
        self.client.post(self.f, dict(op="confirmar", calculo=cal.pk))
        self.r.refresh_from_db()
        self.assertEqual(self.r.t1, 0)
        self.assertIsNone(self.r.t2)

    def test_excel_unidad(self):
        w = load_workbook(BytesIO(unidades.formato(self.c)))
        for col, x in enumerate(["Ecuaciones lineales", "2027-04-19", 0, 10, 45], 2):
            w.active.cell(3, col, x)
        buf = BytesIO()
        w.save(buf)
        subir = lambda: unidades.revisar(
            self.c, self.doc, SimpleUploadedFile("doc.xlsx", buf.getvalue())
        )
        l = subir()
        self.assertEqual(l.errores, [])
        with self.assertRaises(ValueError):
            excel.confirmar(self.c, self.doc, l.pk, "")
        unidades.confirmar(self.c, self.doc, l.pk)
        self.assertTrue(subir().errores)

    def test_notas_cuatro(self):
        w = load_workbook(BytesIO(excel.plantilla(self.c)))
        w.active.delete_rows(6, 10)
        for celda, n in zip("CDE", [75, 90, 70]):
            w.active[celda + "5"] = n
        f = BytesIO()
        w.save(f)
        l = excel.revisar(
            self.c, self.doc, SimpleUploadedFile("cuatro.xlsx", f.getvalue())
        )
        self.assertFalse(l.errores)
        excel.confirmar(self.c, self.doc, l.pk, "")
        self.r.refresh_from_db()
        self.assertEqual(excel.completa(self.r), [45, 75, 90, 70])
        self.client.post(self.f, dict(op="nota", t1=45))
        self.r.refresh_from_db()
        self.assertEqual(excel.completa(self.r), [45, 75, 90, 70])

    def test_roles(self):
        self.client.force_login(self.est)
        for p in ["/estadisticas/", "/prediccion/", self.f, "/gestion/"]:
            self.assertEqual(self.client.get(p).status_code, 403)
        otro = RegistroAnual.objects.exclude(pk=self.r.pk).first()
        self.assertEqual(
            self.client.get("/progreso/", {"registro": otro.pk}).status_code, 404
        )
        self.client.post(
            "/perfil/",
            dict(apodo="Luna", first_name="Otro", usuario=otro.alumno.cuenta.pk),
        )
        self.est.refresh_from_db()
        self.assertEqual(self.est.personal.apodo, "Luna")
        self.assertNotEqual(self.est.first_name, "Otro")
        self.assertContains(
            self.client.post(
                "/perfil/", {"foto": SimpleUploadedFile("falso.jpg", b"no")}
            ),
            "foto válida",
        )
        self.client.force_login(self.adm)
        self.client.post(
            "/gestion/", dict(cuenta=self.est.pk, nombre="Luz Luna", motivo="Acta")
        )
        self.assertEqual(Rectificacion.objects.get().despues, "Luz Luna")
        self.assertEqual(self.client.get("/avatar/").status_code, 403)

    def test_analytics(self):
        self.assertEqual(
            self.client.get("/estadisticas/", dict(grado=4)).context["total"], 7
        )
        self.assertEqual(
            self.client.get("/estadisticas/", dict(tema="Ecuaciones lineales")).context[
                "total"
            ],
            7,
        )
        self.doc.asignaciones.update(activa=False)
        self.assertEqual(self.client.get("/estadisticas/").context["total"], 0)
        self.assertEqual(
            self.client.get("/prediccion/", dict(registro=self.r.pk)).status_code, 404
        )

    def test_homonimos(self):
        f = dict(anio=2025, id="EJEMPLO DOBLE APELLIDO")
        self.assertIn(f["id"], dudosos([f, f.copy()], defaultdict(set)))
        self.assertIn(
            f["id"],
            dudosos(
                [f, dict(anio=2026, id="EJEMPLO DOBLE APELLIDOS")], defaultdict(set)
            ),
        )

    def test_borrador_desactualizado(self):
        self.client.post(
            self.f,
            dict(
                op="puntaje",
                tema="Ecuaciones lineales",
                fecha="2027-04-21",
                obtenido=3,
                maximo=10,
                peso=100,
            ),
        )
        self.client.post(self.f, dict(op="calcular", regla="Acordada"))
        cal = Calculo.objects.get()
        x = Puntaje.objects.get(peso=100)
        self.client.post(
            self.f,
            dict(
                op="corregir",
                punto=x.pk,
                motivo="Revisión",
                obtenido=6,
                maximo=10,
                peso=100,
            ),
        )
        self.assertEqual(x.ajustes.count(), 1)
        self.assertContains(
            self.client.post(self.f, dict(op="confirmar", calculo=cal.pk)), "Recalcula"
        )
