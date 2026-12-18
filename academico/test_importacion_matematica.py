import csv
import re
from base64 import b64decode
from io import BytesIO, StringIO
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from openpyxl import Workbook

from .models import Curso, Estudiante, GestionAcademica, Inscripcion


class VistaPreviaMatematicaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.usuario = get_user_model().objects.create_user(username="consulta", is_staff=True)
        cls.usuario.user_permissions.add(Permission.objects.get(
            content_type__app_label="academico", codename="view_inscripcion",
        ))
        cls.sin_permiso = get_user_model().objects.create_user(username="sin_permiso", is_staff=True)
        cls.sin_permiso.user_permissions.add(Permission.objects.get(
            content_type__app_label="academico", codename="add_inscripcion",
        ))
        cls.sin_admin = get_user_model().objects.create_user(username="sin_admin")
        cls.sin_admin.user_permissions.set(cls.usuario.user_permissions.all())
        curso = Curso.objects.create(grado=1, paralelo="A")
        otro_curso = Curso.objects.create(grado=1, paralelo="B")
        estudiantes = [
            (Estudiante.objects.create(codigo="FICT-OK", activo=False), curso),
            (Estudiante.objects.create(codigo="FICT-DUP"), curso),
            (Estudiante.objects.create(codigo="FICT-OTRO"), otro_curso),
        ]
        for anio in (2024, 2025, 2026):
            gestion = GestionAcademica.objects.create(anio=anio, estado=GestionAcademica.Estado.CERRADA)
            for estudiante, curso_inscrito in estudiantes:
                Inscripcion.objects.create(estudiante=estudiante, gestion=gestion, curso=curso_inscrito)
        gestion_cz = GestionAcademica.objects.get(anio=2026)
        for paralelo, cantidad in (("A", 4), ("B", 2)):
            curso_cz = Curso.objects.create(grado=4, paralelo=paralelo)
            for numero in range(1, cantidad + 1):
                estudiante = Estudiante.objects.create(codigo=f"FICT-CZ{paralelo}-{numero}")
                Inscripcion.objects.create(estudiante=estudiante, gestion=gestion_cz, curso=curso_cz)

    def setUp(self):
        self.url = reverse("admin:academico_inscripcion_vista_previa_matematica")
        self.lista = reverse("admin:academico_inscripcion_changelist")
        self.client.force_login(self.usuario)

    def cargar(self, anio, **datos):
        ruta = Path(__file__).with_name("fixtures") / f"matematica_ficticia_{anio}.xlsx"
        return self.cargar_archivo(ruta.name, ruta.read_bytes(), **datos)

    def cargar_archivo(self, nombre, contenido, **datos):
        return self.client.post(self.url, {
            **datos,
            "archivo": SimpleUploadedFile(nombre, contenido),
        })

    def cargar_cz_con_cambio_en_b(self, coordenada, valor):
        ruta = Path(__file__).with_name("fixtures") / "matematica_ficticia_cz.xlsx"
        copia = BytesIO()
        with ZipFile(ruta) as original, ZipFile(copia, "w") as modificado:
            for nombre in original.namelist():
                contenido = original.read(nombre)
                if nombre == "xl/worksheets/sheet2.xml":
                    raiz = ElementTree.fromstring(contenido)
                    celda = raiz.find(f".//{{*}}c[@r='{coordenada}']")
                    valor_almacenado = celda.find("{*}v")
                    if valor is None:
                        celda.remove(valor_almacenado)
                    else:
                        valor_almacenado.text = valor
                    contenido = ElementTree.tostring(raiz, encoding="utf-8")
                modificado.writestr(nombre, contenido)
        return self.cargar_archivo(ruta.name, copia.getvalue())

    def estado_academico(self):
        return [
            list(modelo.objects.order_by("pk").values())
            for modelo in (GestionAcademica, Curso, Estudiante, Inscripcion)
        ]

    def verificar_resultado(self, respuesta, hoja, anio):
        self.assertContains(respuesta, "Notas de Matemática")
        self.assertContains(respuesta, "<td>0</td>", html=True)
        self.assertContains(respuesta, "<h2>Resumen de cobertura del archivo</h2>", html=True)
        self.assertContains(
            respuesta,
            '<tr><th scope="row">T1</th><td>4</td><td>1</td><td>0</td><td>0</td><td>0</td></tr>',
            html=True,
        )
        resultado = respuesta.context["resultados"][0]
        self.assertEqual(resultado["resumen_hojas"], {
            hoja: {"total": 6, "validas": 1, "pendientes": 1, "con_error": 4},
        })
        (cobertura,) = resultado["coberturas"]
        self.assertEqual(cobertura["disponibilidad_t3"], {
            "con_t1_t2": 1, "con_t1_t2_t3": 1,
            "filas_con_t1_t2_numericas": 5, "filas_con_t1_t2_t3_numericas": 5,
        })
        self.assertEqual(
            (cobertura["gestion"], cobertura["grado"], cobertura["paralelo"]), (anio, 1, "A"),
        )
        self.assertEqual(cobertura["codigos"], ["FICT-AUSENTE", "FICT-DUP", "FICT-OK", "FICT-OTRO"])
        self.assertEqual(cobertura["filas_sin_codigo"], 1)
        self.assertEqual(cobertura["codigos_duplicados"], 1)
        self.assertEqual(cobertura["codigos_con_problemas_de_inscripcion"], 2)
        self.assertEqual(
            [
                (
                    periodo["periodo"], periodo["codigos_unicos"], periodo["utilizables"],
                    periodo["vacias"], periodo["formulas_sin_resultado"], periodo["no_numericas"],
                )
                for periodo in cobertura["periodos"]
            ],
            [
                ("T1", 4, 1, 0, 0, 0),
                ("T2", 4, 1, 1, 0, 0),
                ("T3", 4, 1, 0, 1, 0),
                ("Anual", 4, 1, 0, 0, 1),
            ],
        )
        filas_validas = resultado["filas"][:4]
        self.assertEqual([fila["nota"] for fila in filas_validas], [0, 21, 32, 43])
        self.assertEqual([fila["periodo"] for fila in filas_validas], ["T1", "T2", "T3", "Anual"])
        for fila in filas_validas:
            self.assertEqual(
                (fila["gestion"], fila["grado"], fila["paralelo"], fila["codigo"], fila["estado"]),
                (anio, 1, "A", "FICT-OK", "Válida"),
            )
        incidencias = resultado["incidencias"]
        for fila, motivo in [
            (7, "Código interno duplicado"),
            (8, "Código interno duplicado"),
            (7, "T2: Celda vacía"),
            (7, "T3: Fórmula sin resultado almacenado"),
            (7, "Anual: Valor no numérico"),
            (9, "El curso difiere"),
            (10, "No existe inscripción"),
            (11, "Falta el código interno"),
        ]:
            with self.subTest(fila=fila, motivo=motivo):
                self.assertTrue(any(
                    origen == hoja and numero == fila and motivo in mensaje
                    for origen, numero, mensaje in incidencias
                ), incidencias)

    def test_centralizador_2024_no_modifica_registros(self):
        antes = self.estado_academico()
        self.assertContains(self.client.get(self.lista), self.url)
        self.verificar_resultado(self.cargar(2024), "CENTRALIZADOR", 2024)
        self.assertEqual(self.estado_academico(), antes)

    def test_centralizador_institucional_2024_separa_notas_y_vinculos(self):
        gestion = GestionAcademica.objects.get(anio=2024)
        curso = Curso.objects.get(grado=4, paralelo="A")
        estudiante = Estudiante.objects.create(codigo="FICT-INSTITUCIONAL")
        Inscripcion.objects.create(gestion=gestion, curso=curso, estudiante=estudiante)
        antes = self.estado_academico()
        libro = Workbook()
        hoja = libro.active
        hoja.title = "CENTRALIZADOR"
        for celda, valor in {
            "W2": 2024, "V5": "Matemática", "X7": "4º", "X9": "A",
            "A13": "N°", "B13": "APELLIDOS Y NOMBRES",
            "J13": "1er TRIMESTRE", "M13": "2do TRIMESTRE", "P13": "3er TRIMESTRE",
            "L14": "NOTA", "O14": "NOTA", "R14": "NOTA", "S14": "Código interno",
            "T13": "PROMEDIO CUANTITATIVO ANUAL", "T15": "ANUAL",
            "B14": "Texto de encabezado", "B15": "Texto de encabezado",
            "D22": "=1+1",
        }.items():
            hoja[celda] = valor
        for numero, (codigo, t3) in enumerate((
            (estudiante.codigo, 0), (None, 81), (None, None), (None, "=1+1"),
        ), start=16):
            hoja[f"A{numero}"] = numero - 15
            hoja[f"B{numero}"] = f"Estudiante ficticio {numero}"
            for columna, valor in zip("LORST", (0, 70, t3, codigo, 65)):
                hoja[f"{columna}{numero}"] = valor

        def cargar():
            archivo = BytesIO()
            libro.save(archivo)
            return self.cargar_archivo("centralizador_institucional_ficticio.xlsx", archivo.getvalue())

        respuesta = cargar()
        self.assertContains(respuesta, "Filas con T1, T2 y T3 numéricas: 2")
        self.assertContains(respuesta, "De esas inscripciones, con T3 utilizable: 1 (aptas para exportación)")
        (resultado,) = respuesta.context["resultados"]
        (cobertura,) = resultado["coberturas"]
        self.assertEqual(cobertura["casos_completos_t3"], [(2024, 4, "A", estudiante.codigo, 0, 70, 0)])
        self.assertEqual(resultado["resumen_hojas"]["CENTRALIZADOR"], {
            "total": 4, "validas": 1, "pendientes": 1, "con_error": 2,
        })
        self.assertIn(("CENTRALIZADOR", 18, "T3: Celda vacía."), resultado["incidencias"])
        self.assertIn(("CENTRALIZADOR", 19, "T3: Fórmula sin resultado almacenado."), resultado["incidencias"])
        self.assertIn("csv_t3", resultado)

        del hoja["S14"]
        (resultado,) = cargar().context["resultados"]
        (cobertura,) = resultado["coberturas"]
        self.assertEqual(cobertura["filas_sin_codigo"], 4)
        self.assertEqual(cobertura["disponibilidad_t3"]["filas_con_t1_t2_t3_numericas"], 2)
        self.assertNotIn("csv_t3", resultado)

        hoja["O14"] = "Otra columna"
        (resultado,) = cargar().context["resultados"]
        self.assertIn(("CENTRALIZADOR", "O14", "Encabezado institucional incorrecto."), resultado["incidencias"])
        self.assertEqual(resultado["filas"], [])
        libro.close()
        self.assertEqual(self.estado_academico(), antes)

    def test_boletin_pide_confirmacion_y_acepta_2025_y_2026(self):
        antes = self.estado_academico()
        respuesta = self.cargar(2025)
        self.assertContains(respuesta, "vuelva a seleccionar")
        self.assertNotContains(respuesta, "Resumen de cobertura del archivo")
        self.assertEqual(respuesta.context["resultados"][0]["filas"], [])
        self.assertEqual(
            respuesta.context["resultados"][0]["por_confirmar"], ["gestion", "grado", "paralelo"],
        )
        for anio in (2025, 2026):
            self.verificar_resultado(
                self.cargar(2025, gestion=anio, grado=1, paralelo="a"), "BOLETIN", anio,
            )
        respuesta = self.cargar(2025, gestion=2024, grado=1, paralelo="A")
        self.assertContains(respuesta, "La gestión no corresponde al formato")
        self.assertEqual(respuesta.context["resultados"][0]["filas"], [])
        self.assertEqual(self.estado_academico(), antes)

    def test_boletin_institucional_2025_y_2026(self):
        antes = self.estado_academico()
        libro = Workbook()
        portada = libro.active
        portada.title = "CARATULA"
        hoja = libro.create_sheet("BOLETIN")
        for celda, valor in {
            "Z5": "Matemática", "AB7": "4º", "AB9": "A",
            "A15": "N°", "B15": "APELLIDOS Y NOMBRES",
            "J15": "1er TRIMESTRE", "N15": "2do TRIMESTRE", "R15": "3er TRIMESTRE",
            "W15": "PROMEDIO ANUAL", "W16": "ANUAL CUANTITATIVO",
            "L16": "VALORACIÓN CUANTITATIVA", "P16": "VALORACIÓN CUANTITATIVA",
            "T16": "VALORACIÓN CUANTITATIVA", "D25": "=1+1",
        }.items():
            hoja[celda] = valor
        for fila, t3 in enumerate((0, None, "=1+1"), start=18):
            hoja[f"A{fila}"] = fila - 17
            hoja[f"B{fila}"] = f"Estudiante ficticio {fila}"
            for columna, nota in zip("LPTW", (0, 70, t3, 80)):
                hoja[f"{columna}{fila}"] = nota

        def cargar():
            archivo = BytesIO()
            libro.save(archivo)
            return self.cargar_archivo("boletin_institucional_ficticio.xlsx", archivo.getvalue())

        for anio in (2025, 2026):
            with self.subTest(anio=anio):
                portada["F13"] = anio
                hoja["B17"] = "Texto auxiliar" if anio == 2026 else None
                respuesta = cargar()
                self.assertContains(respuesta, "Filas con T1 y T2 numéricas: 3")
                self.assertContains(respuesta, "Filas con T1, T2 y T3 numéricas: 1")
                (resultado,) = respuesta.context["resultados"]
                (cobertura,) = resultado["coberturas"]
                self.assertEqual((cobertura["gestion"], cobertura["grado"], cobertura["paralelo"]), (anio, 4, "A"))
                self.assertEqual(resultado["resumen_hojas"]["BOLETIN"], {
                    "total": 3, "validas": 0, "pendientes": 1, "con_error": 2,
                })
                self.assertEqual(cobertura["filas_sin_codigo"], 3)
                self.assertEqual(cobertura["casos_completos_t3"], [])
                self.assertNotIn("csv_t3", resultado)
                self.assertIn(("BOLETIN", 19, "T3: Celda vacía."), resultado["incidencias"])
                self.assertIn(("BOLETIN", 20, "T3: Fórmula sin resultado almacenado."), resultado["incidencias"])

        hoja["P16"] = "Otra columna"
        portada["F13"] = 2024
        (resultado,) = cargar().context["resultados"]
        self.assertIn(("BOLETIN", "P16", "Encabezado institucional incorrecto."), resultado["incidencias"])
        self.assertIn(("BOLETIN", "CARATULA!F13", "La gestión no corresponde al formato institucional."),
                      resultado["incidencias"])
        self.assertEqual(resultado["filas"], [])
        libro.close()
        self.assertEqual(self.estado_academico(), antes)

    def test_sin_permiso_de_consulta_no_puede_abrir_ni_cargar(self):
        self.client.force_login(self.sin_permiso)
        self.assertEqual(self.client.get(self.lista).status_code, 403)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.cargar(2024).status_code, 403)

    def test_permiso_de_consulta_sin_acceso_admin(self):
        self.client.force_login(self.sin_admin)
        respuesta = self.client.get(self.url)
        self.assertEqual(respuesta.status_code, 302)
        self.assertTrue(respuesta.url.startswith(reverse("admin:login")))

    def test_cz_cobertura_t1_por_paralelo_y_sin_guardar(self):
        antes = self.estado_academico()
        respuesta = self.cargar("cz")
        self.assertContains(respuesta, "Gestión 2026 · Grado 4 · Paralelo A")
        self.assertContains(respuesta, "Gestión 2026 · Grado 4 · Paralelo B")
        self.assertContains(respuesta, "<td>0</td>", html=True)
        self.assertContains(respuesta, "T2 y T3 no disponibles en esta vista previa", count=2)
        self.assertNotContains(respuesta, "data:text/csv")
        self.assertNotContains(respuesta, "Este archivo no tiene inscripciones")
        resultado = respuesta.context["resultados"][0]
        self.assertEqual(resultado["resumen_hojas"], {
            "CZ 4ºA": {"total": 4, "validas": 1, "pendientes": 0, "con_error": 3},
            "CZ 4ºB": {"total": 2, "validas": 2, "pendientes": 0, "con_error": 0},
        })
        self.assertEqual(
            [
                (grupo["gestion"], grupo["grado"], grupo["paralelo"], grupo["periodos"])
                for grupo in resultado["coberturas"]
            ],
            [
                (2026, 4, "A", [{
                    "periodo": "T1", "codigos_unicos": 4, "utilizables": 1,
                    "vacias": 1, "formulas_sin_resultado": 1, "no_numericas": 1,
                }]),
                (2026, 4, "B", [{
                    "periodo": "T1", "codigos_unicos": 2, "utilizables": 2,
                    "vacias": 0, "formulas_sin_resultado": 0, "no_numericas": 0,
                }]),
            ],
        )
        self.assertEqual(
            [(fila["periodo"], fila["nota"], fila["estado"]) for fila in resultado["filas"]],
            [
                ("T1", 0, "Válida"), ("T1", None, "Celda vacía"),
                ("T1", None, "Fórmula sin resultado almacenado"),
                ("T1", "texto", "Valor no numérico"),
                ("T1", 78, "Válida"), ("T1", 90, "Válida"),
            ],
        )
        self.assertEqual(self.estado_academico(), antes)

    def test_cz_reconoce_estudiantes_y_excluye_el_pie(self):
        libro = Workbook()
        hoja = libro.active
        hoja.title = "CZ 4ºA"
        for celda, valor in {
            "W2": 2026, "V5": "Matemática", "X9": "A",
            "A13": "N°", "B13": "APELLIDOS Y NOMBRES", "J13": "1er trimestre",
            "L14": "Nota", "S14": "Código interno",
            "A16": 1, "B16": "Estudiante ficticio", "L16": 0,
            "A17": 2, "B17": "Otro estudiante ficticio",
            "A18": 3, "B18": 0, "L18": "=1+1",
            "D20": "=1+1", "B21": "Texto auxiliar",
        }.items():
            hoja[celda] = valor
        archivo = BytesIO()
        libro.save(archivo)
        libro.close()
        respuesta = self.cargar_archivo("cz_ficticio_con_pie.xlsx", archivo.getvalue())
        self.assertEqual(respuesta.status_code, 200)
        (resultado,) = respuesta.context["resultados"]
        self.assertEqual(resultado["resumen_hojas"], {
            "CZ 4ºA": {"total": 2, "validas": 0, "pendientes": 1, "con_error": 1},
        })
        self.assertEqual([fila["numero"] for fila in resultado["filas"]], [16, 17])
        self.assertEqual({ubicacion for _, ubicacion, _ in resultado["incidencias"]}, {16, 17})

    def test_cz_incidencia_en_b_no_bloquea_a(self):
        for celda, valor, mensaje in (
            ("X9", "A", "El paralelo contradice el nombre"),
            ("V5", "Otra área", "El área debe ser Matemática"),
            ("W2", None, "Falta la gestión"),
            ("J13", "2do trimestre", "Se esperaba el encabezado del primer trimestre"),
            ("L14", "Otra columna", "Se esperaba el subencabezado Nota"),
        ):
            with self.subTest(celda=celda):
                respuesta = self.cargar_cz_con_cambio_en_b(celda, valor)
                self.assertContains(respuesta, mensaje)
                resultado = respuesta.context["resultados"][0]
                self.assertEqual([grupo["paralelo"] for grupo in resultado["coberturas"]], ["A"])
                self.assertEqual({fila["hoja"] for fila in resultado["filas"]}, {"CZ 4ºA"})
                ubicacion = "J13:L13" if celda == "J13" else celda
                self.assertTrue(any(
                    hoja == "CZ 4ºB" and origen == ubicacion and mensaje in motivo
                    for hoja, origen, motivo in resultado["incidencias"]
                ))

    def test_cz_sin_columna_de_codigo_previsualiza_sin_vincular(self):
        respuesta = self.cargar_cz_con_cambio_en_b("D14", "Otro identificador")
        self.assertContains(respuesta, "Falta la columna Código interno")
        resultado = respuesta.context["resultados"][0]
        cobertura_b = resultado["coberturas"][1]
        self.assertEqual(cobertura_b["filas_sin_codigo"], 2)
        self.assertEqual(cobertura_b["periodos"][0]["utilizables"], 0)
        self.assertEqual(
            [
                (fila["codigo"], fila["nota"], fila["estado"])
                for fila in resultado["filas"] if fila["hoja"] == "CZ 4ºB"
            ],
            [("", 78, "Sin vínculo con inscripción"), ("", 90, "Sin vínculo con inscripción")],
        )

    def test_cz_excluye_fila_sin_codigo_y_codigo_inscrito_en_otro_paralelo(self):
        inscripcion = Inscripcion.objects.get(
            gestion__anio=2026, estudiante__codigo="FICT-CZB-2",
        )
        inscripcion.curso = Curso.objects.get(grado=4, paralelo="A")
        inscripcion.save()
        antes = self.estado_academico()

        respuesta = self.cargar_cz_con_cambio_en_b("D16", None)
        self.assertContains(respuesta, "Falta el código interno para vincular la inscripción.")
        self.assertContains(respuesta, "El curso difiere de la inscripción (4 A).")
        resultado = respuesta.context["resultados"][0]
        cobertura_a, cobertura_b = resultado["coberturas"]
        self.assertEqual(cobertura_a["periodos"][0]["utilizables"], 1)
        self.assertEqual(cobertura_b["periodos"][0]["utilizables"], 0)
        self.assertEqual(cobertura_b["codigos"], ["FICT-CZB-2"])
        self.assertEqual(cobertura_b["filas_sin_codigo"], 1)
        self.assertEqual(cobertura_b["codigos_con_problemas_de_inscripcion"], 1)
        self.assertEqual(
            [(fila["numero"], fila["estado"]) for fila in resultado["filas"]
             if fila["hoja"] == "CZ 4ºB"],
            [(16, "Sin vínculo con inscripción"), (17, "Con incidencias")],
        )
        self.assertEqual(self.estado_academico(), antes)

    def test_piloto_cz_4a_codigo_en_s14_resume_filas_y_no_persiste(self):
        gestion = GestionAcademica.objects.create(anio=2023)
        for inscripcion in Inscripcion.objects.filter(gestion__anio=2026, curso__grado=4):
            Inscripcion.objects.create(
                gestion=gestion, curso=inscripcion.curso, estudiante=inscripcion.estudiante,
            )
        antes = self.estado_academico()

        libro = Workbook()
        hoja = libro.active
        hoja.title = "CZ 4ºA"
        for celda, valor in {
            "W2": 2023, "V5": "Matemática", "X9": "A",
            "J13": "1er trimestre", "L14": "Nota", "S14": "Código interno",
        }.items():
            hoja[celda] = valor
        for fila, (codigo, nota) in enumerate((
            ("FICT-CZA-1", 0),
            ("FICT-CZA-2", 75),
            ("FICT-CZA-2", 80),
            ("FICT-AUSENTE", 60),
            ("FICT-CZB-1", 65),
            (None, 70),
            ("FICT-CZA-3", None),
            (None, None),
        ), start=16):
            hoja.cell(fila, 1, fila - 15)
            hoja.cell(fila, 19, codigo)
            hoja.cell(fila, 12, nota)
        contenido = BytesIO()
        libro.save(contenido)
        libro.close()

        for _ in range(2):
            respuesta = self.cargar_archivo("piloto_ficticio_4a.xlsx", contenido.getvalue())
            self.assertContains(
                respuesta,
                '<tr><th scope="row">CZ 4ºA</th><td>8</td><td>1</td><td>1</td><td>6</td></tr>',
                html=True,
            )
            resultado = respuesta.context["resultados"][0]
            (cobertura,) = resultado["coberturas"]
            self.assertEqual((cobertura["gestion"], cobertura["grado"], cobertura["paralelo"]), (2023, 4, "A"))
            (periodo,) = cobertura["periodos"]
            self.assertEqual((periodo["periodo"], periodo["utilizables"], periodo["vacias"]), ("T1", 1, 2))
            self.assertEqual((resultado["filas"][0]["nota"], resultado["filas"][0]["estado"]), (0, "Válida"))
            self.assertCountEqual(resultado["incidencias"], [
                ("CZ 4ºA", 17, "Código interno duplicado en el libro."),
                ("CZ 4ºA", 18, "Código interno duplicado en el libro."),
                ("CZ 4ºA", 19, "No existe inscripción para este código en la gestión."),
                ("CZ 4ºA", 20, "El curso difiere de la inscripción (4 B)."),
                ("CZ 4ºA", 21, "Falta el código interno para vincular la inscripción."),
                ("CZ 4ºA", 22, "T1: Celda vacía."),
                ("CZ 4ºA", 23, "Falta el código interno para vincular la inscripción."),
                ("CZ 4ºA", 23, "T1: Celda vacía."),
            ])
            self.assertEqual(self.estado_academico(), antes)

    def test_compara_formatos_con_codigos_compartidos_y_archivos_invalidos(self):
        antes = self.estado_academico()
        self.assertContains(self.client.get(self.url), 'multiple')
        directorio = Path(__file__).with_name("fixtures")
        archivos = [
            SimpleUploadedFile(nombre, (directorio / nombre).read_bytes())
            for nombre in (
                "matematica_ficticia_2024.xlsx",
                "matematica_ficticia_2025.xlsx",
                "matematica_ficticia_cz.xlsx",
            )
        ]
        respuesta = self.client.post(self.url, {
            "archivo": [
                archivos[0],
                SimpleUploadedFile("corrupto.xlsx", b"contenido ficticio"),
                archivos[1],
                SimpleUploadedFile("extension.txt", b"contenido ficticio"),
                archivos[2],
                SimpleUploadedFile("copia_2024.xlsx", (directorio / archivos[0].name).read_bytes()),
            ],
            "gestion": 2025,
            "grado": 1,
            "paralelo": "A",
        })
        self.assertContains(respuesta, "Filtrar cobertura por paralelo")
        self.assertContains(respuesta, '<option value="B">B</option>', html=True)
        self.assertContains(respuesta, "<td>0</td><td>Válida</td>", count=4)
        self.assertContains(
            respuesta,
            "<tr><td>matematica_ficticia_2024.xlsx</td><td>CENTRALIZADOR</td><td>7</td>"
            "<td>Código interno duplicado en el libro.</td></tr>",
            html=True,
        )
        centralizador, corrupto, boletin, extension, cz, copia = respuesta.context["resultados"]
        self.assertContains(respuesta, "Descargar CSV de inscripciones", count=3)
        for resultado, nombre in (
            (centralizador, "matematica_ficticia_2024-t1-t2-t3.csv"),
            (boletin, "matematica_ficticia_2025-t1-t2-t3.csv"),
            (copia, "copia_2024-t1-t2-t3.csv"),
        ):
            self.assertEqual(resultado["csv_t3"]["nombre"], nombre)
        self.assertEqual(centralizador["coberturas"], copia["coberturas"])
        self.assertEqual(centralizador["resumen_hojas"], copia["resumen_hojas"])
        for resultado, anio in ((centralizador, 2024), (boletin, 2025)):
            (cobertura,) = resultado["coberturas"]
            self.assertEqual((cobertura["gestion"], cobertura["grado"], cobertura["paralelo"]), (anio, 1, "A"))
            self.assertIn("FICT-OK", cobertura["codigos"])
            self.assertEqual(cobertura["periodos"][0]["utilizables"], 1)
            self.assertEqual(cobertura["codigos_duplicados"], 1)
        self.assertEqual(
            [(grupo["paralelo"], grupo["periodos"][0]["periodo"]) for grupo in cz["coberturas"]],
            [("A", "T1"), ("B", "T1")],
        )
        for archivo, nombre, motivo in (
            (corrupto, "corrupto.xlsx", "No se pudo leer el archivo XLSX."),
            (extension, "extension.txt", "Seleccione un archivo .xlsx."),
        ):
            self.assertEqual(archivo["incidencias"], [("—", "—", motivo)])
            self.assertContains(respuesta, f"<tr><td>{nombre}</td><td>—</td><td>—</td><td>{motivo}</td></tr>", html=True)
        self.assertEqual(self.estado_academico(), antes)

    def test_disponibilidad_t3_por_archivo_cuenta_inscripciones_con_t1_y_t2(self):
        gestion = GestionAcademica.objects.get(anio=2024)
        curso = Curso.objects.get(grado=1, paralelo="A")
        for codigo in ("FICT-SIN-T2", "FICT-SIN-T3", "FICT-SIN-T1"):
            Inscripcion.objects.create(
                gestion=gestion, curso=curso, estudiante=Estudiante.objects.create(codigo=codigo),
            )
        antes = self.estado_academico()
        libro = Workbook()
        hoja = libro.active
        hoja.title = "CENTRALIZADOR"
        for celda, valor in {
            "A1": "Matemática", "A2": "Gestión", "B2": 2024, "A3": "Grado", "B3": 1,
            "A4": "Paralelo", "B4": "A", "A5": "Código interno",
            "L5": "T1", "O5": "T2", "R5": "T3", "T5": "Anual",
        }.items():
            hoja[celda] = valor
        for fila, valores in enumerate((
            ("FICT-OK", 0, 0, 0),
            ("FICT-SIN-T2", 65, None, 80),
            ("FICT-SIN-T3", 70, 0, None),
            ("FICT-SIN-T1", None, 75, 80),
            ("FICT-DUP", 65, 70, 75),
            ("FICT-DUP", 80, 85, 90),
            ("FICT-OTRO", 65, 70, 75),
            ("FICT-AUSENTE", 65, 70, 75),
            (None, 65, 70, 75),
        ), start=6):
            for columna, valor in zip((1, 12, 15, 18), valores):
                hoja.cell(fila, columna, valor)
        primero = BytesIO()
        libro.save(primero)
        hoja["R6"] = None
        segundo = BytesIO()
        libro.save(segundo)
        libro.close()

        respuesta = self.client.post(self.url, {"archivo": [
            SimpleUploadedFile("con-t3.xlsx", primero.getvalue()),
            SimpleUploadedFile("sin-t3.xlsx", segundo.getvalue()),
        ]})
        self.assertContains(respuesta, "Inscripciones únicas con T1 y T2 utilizables: 2", count=2)
        self.assertContains(respuesta, "De esas inscripciones, con T3 utilizable: 1", count=1)
        self.assertContains(respuesta, "De esas inscripciones, con T3 utilizable: 0", count=1)
        self.assertEqual(
            [archivo["coberturas"][0]["disponibilidad_t3"] for archivo in respuesta.context["resultados"]],
            [
                {"con_t1_t2": 2, "con_t1_t2_t3": 1, "filas_con_t1_t2_numericas": 7, "filas_con_t1_t2_t3_numericas": 6},
                {"con_t1_t2": 2, "con_t1_t2_t3": 0, "filas_con_t1_t2_numericas": 7, "filas_con_t1_t2_t3_numericas": 5},
            ],
        )
        self.assertContains(respuesta, "Este archivo no tiene inscripciones con T1, T2 y T3 utilizables.", count=1)
        self.assertContains(respuesta, 'download="con-t3-t1-t2-t3.csv"')
        self.assertNotContains(respuesta, 'download="sin-t3-t1-t2-t3.csv"')
        (contenido_csv,) = re.findall(
            r'href="data:text/csv;charset=utf-8;base64,([^"]+)"', respuesta.content.decode(),
        )
        filas_csv = list(csv.reader(StringIO(b64decode(contenido_csv).decode("utf-8-sig"))))
        self.assertEqual(filas_csv, [
            ["Gestión", "Grado", "Paralelo", "Código interno", "T1", "T2", "T3"],
            ["2024", "1", "A", "FICT-OK", "0", "0", "0"],
        ])
        resumen = respuesta.context["resultados"][0]["coberturas"][0]["disponibilidad_t3"]
        self.assertEqual(len(filas_csv) - 1, resumen["con_t1_t2_t3"])
        for usuario, estado in ((self.sin_permiso, 403), (self.sin_admin, 302)):
            self.client.force_login(usuario)
            respuesta = self.cargar_archivo("con-t3.xlsx", primero.getvalue())
            self.assertEqual(respuesta.status_code, estado)
            self.assertNotIn(b"data:text/csv", respuesta.content)
        self.assertEqual(self.estado_academico(), antes)
