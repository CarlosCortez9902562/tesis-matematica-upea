import csv
import subprocess
import sys
from io import BytesIO, StringIO
from pathlib import Path
from uuid import uuid4

from django.core.management import call_command
from django.test import SimpleTestCase
from openpyxl import Workbook, load_workbook

from .correspondencias import COLUMNAS
from .importacion_matematica import localizar_filas_xlsx


class ValidarCorrespondenciasTests(SimpleTestCase):
    def test_cz_solo_lee_anual_en_modo_explicito_con_encabezado_correcto(self):
        libro = Workbook()
        hoja = libro.active
        hoja.title = "CZ 4ºA"
        for celda, valor in {
            "W2": 2024, "V5": "Matemática", "X9": "A", "J13": "1er trimestre",
            "L14": "Nota", "T13": "Promedio cuantitativo anual", "T15": "Anual",
            "A16": 1, "L16": 0, "T16": 50,
        }.items():
            hoja[celda] = valor

        def notas(**opciones):
            archivo = BytesIO()
            libro.save(archivo)
            return localizar_filas_xlsx(archivo, **opciones)[hoja.title, 16][2]

        self.assertEqual(notas(), {"T1": 0})
        self.assertEqual(notas(anual=True), {"T1": 0, "Anual": 50})
        hoja["T15"] = "Otra columna"
        self.assertEqual(notas(anual=True), {"T1": 0})
        libro.close()

    def test_exportacion_anual_exige_t1_y_anual_validas_sin_t2_ni_t3(self):
        carpeta = Path.cwd() / f"prueba_anual_{uuid4().hex}"
        carpeta.mkdir()
        self.addCleanup(carpeta.rmdir)
        central, boletin, tabla, exportado = (
            carpeta / nombre for nombre in ("central.xlsx", "boletin.xlsx", "tabla.csv", "anual.csv")
        )
        for ruta in (central, boletin, tabla, exportado):
            self.addCleanup(ruta.unlink, missing_ok=True)
        self.crear_planillas(central, boletin)
        filas = []
        for ruta, hoja, gestion, inicio, col_anual in (
            (central, "CENTRALIZADOR", 2024, 16, "T"), (boletin, "BOLETIN", 2025, 18, "W"),
        ):
            libro = load_workbook(ruta)
            ws = libro[hoja]
            for i, (t1, anual) in enumerate(((0, 50), (60, 51), (65, None), (65, 101), (-1, 80))):
                numero = inicio + i
                ws[f"A{numero}"] = i + 1
                ws[f"B{numero}"] = f"Estudiante ficticio {numero}"
                ws[f"L{numero}"] = t1
                ws[f"{col_anual}{numero}"] = anual
                filas.append((ruta.name, hoja, numero, gestion, 4, "A", f"FICT-{gestion}-{i}", "Verificada"))
            libro.save(ruta)
            libro.close()
        with tabla.open("w", encoding="utf-8-sig", newline="") as f:
            escritor = csv.writer(f, delimiter=";")
            escritor.writerow(COLUMNAS)
            escritor.writerows(filas)
        conteo = StringIO()
        call_command(
            "preparar_csv_evaluacion", str(tabla), "--modo", "anual", "--salida", str(exportado), stdout=conteo,
        )
        self.assertIn("2024;2;0;0;3;0;2", conteo.getvalue())
        self.assertIn("2025;2;0;0;3;0;2", conteo.getvalue())
        with exportado.open(encoding="utf-8-sig", newline="") as f:
            cabecera, *filas_exportadas = csv.reader(f)
        self.assertEqual(cabecera, ["Gestión", "Grado", "Paralelo", "Código interno", "T1", "Anual"])
        self.assertEqual([f[-2:] for f in filas_exportadas], [["0", "50"], ["60", "51"]] * 2)
        evaluador = Path(__file__).resolve().parents[1] / "scripts" / "evaluar_matematica.py"
        resultado = subprocess.run(
            [sys.executable, "-X", "utf8", str(evaluador), str(exportado), "--modo", "anual", "--demo-ficticia"],
            capture_output=True, encoding="utf-8", check=False,
        )
        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        self.assertIn("Entradas: T1\n", resultado.stdout)
        self.assertIn("Entrenamiento 2024: 2 casos en total, 1 de bajo rendimiento", resultado.stdout)
        self.assertIn("Evaluación 2025: 2 casos en total, 1 de bajo rendimiento", resultado.stdout)

    def test_valida_centralizador_y_boletin_sin_consultar_inscripciones(self):
        carpeta = Path.cwd() / f"prueba_correspondencias_{uuid4().hex}"
        carpeta.mkdir()
        self.addCleanup(carpeta.rmdir)
        for nombre in ("centralizador.xlsx", "boletin.xlsx", "correspondencias_ficticias.csv"):
            self.addCleanup((carpeta / nombre).unlink, missing_ok=True)
        centralizador = carpeta / "centralizador.xlsx"
        boletin = carpeta / "boletin.xlsx"
        self.crear_planillas(centralizador, boletin)
        tabla = carpeta / "correspondencias_ficticias.csv"
        filas = [
            ("centralizador.xlsx", "CENTRALIZADOR", 16, 2024, 4, "A", "FICT-ESTABLE", "Verificada"),
            ("boletin.xlsx", "BOLETIN", 18, 2025, 4, "A", "FICT-ESTABLE", "Verificada"),
            ("centralizador.xlsx", "CENTRALIZADOR", 17, 2024, 4, "A", "", "Pendiente"),
            ("boletin.xlsx", "BOLETIN", 19, 2025, 4, "A", "FICT-REPETIDO", "Verificada"),
            ("boletin.xlsx", "BOLETIN", 20, 2025, 4, "A", "FICT-REPETIDO", "Verificada"),
            ("boletin.xlsx", "BOLETIN", 20, 2025, 4, "A", "FICT-OTRO", "Verificada"),
            ("boletin.xlsx", "CENTRALIZADOR", 18, 2025, 4, "A", "FICT-HOJA", "Verificada"),
            ("boletin.xlsx", "BOLETIN", 17, 2025, 4, "A", "FICT-FILA", "Verificada"),
            ("boletin.xlsx", "BOLETIN", 18, 2024, 4, "A", "FICT-GESTION", "Verificada"),
            ("boletin.xlsx", "BOLETIN", 18, 2025, 5, "A", "FICT-GRADO", "Verificada"),
            ("boletin.xlsx", "BOLETIN", 18, 2025, 4, "B", "FICT-PARALELO", "Verificada"),
            ("ausente.xlsx", "BOLETIN", 18, 2025, 4, "A", "FICT-ARCHIVO", "Verificada"),
        ]
        with tabla.open("w", encoding="utf-8-sig", newline="") as salida:
            escritor = csv.writer(salida, delimiter=";")
            escritor.writerow(COLUMNAS)
            escritor.writerows(filas)
        antes = [archivo.read_bytes() for archivo in (centralizador, boletin, tabla)]

        salida = StringIO()
        call_command("validar_correspondencias", str(tabla), stdout=salida)
        conteos = {
            (fila["gestion"], fila["grado"], fila["paralelo"]): tuple(map(int, list(fila.values())[3:]))
            for fila in csv.DictReader(StringIO(salida.getvalue()), delimiter=";")
        }
        self.assertEqual(conteos, {
            ("2024", "4", "A"): (3, 1, 1, 0, 0, 1, 0, 1),
            ("2025", "4", "A"): (7, 1, 0, 2, 2, 3, 0, 1),
            ("2025", "4", "B"): (1, 0, 0, 0, 0, 1, 0, 0),
            ("2025", "5", "A"): (1, 0, 0, 0, 0, 1, 0, 0),
        })
        self.assertNotIn("FICT-", salida.getvalue())
        self.assertEqual([archivo.read_bytes() for archivo in (centralizador, boletin, tabla)], antes)

    def test_prepara_csv_y_evalua_sin_filtrar_codigo_compartido_en_la_exportacion(self):
        carpeta = Path.cwd() / f"prueba_evaluacion_{uuid4().hex}"
        carpeta.mkdir()
        self.addCleanup(carpeta.rmdir)
        centralizador, boletin, tabla_2024, tabla_2025, exportado = (
            carpeta / nombre for nombre in ("central.xlsx", "boletin.xlsx", "2024.csv", "2025.csv", "evaluacion.csv")
        )
        for ruta in (centralizador, boletin, tabla_2024, tabla_2025, exportado):
            self.addCleanup(ruta.unlink, missing_ok=True)
        self.crear_planillas(centralizador, boletin)

        for planilla, hoja, anio, inicio, columnas, tabla, casos in (
            (centralizador, "CENTRALIZADOR", 2024, 16, "LOR", tabla_2024, (
                ("FICT-COMPARTIDO", 0, 20, 25), ("FICT-24-BAJO", 30, 35, 40),
                ("FICT-24-SUFICIENTE", 80, 85, 90), ("", 50, 55, 60),
                ("FICT-SIN-T3", 55, 60, None),
            )),
            (boletin, "BOLETIN", 2025, 18, "LPT", tabla_2025, (
                ("FICT-COMPARTIDO", 90, 85, 80), ("FICT-25-BAJO", 20, 25, 30),
                ("FICT-25-SUFICIENTE", 70, 75, 80), ("FICT-REPETIDO", 70, 75, 80),
                ("FICT-REPETIDO", 75, 80, 85),
            )),
        ):
            libro = load_workbook(planilla)
            ws = libro[hoja]
            with tabla.open("w", encoding="utf-8-sig", newline="") as archivo:
                escritor = csv.writer(archivo, delimiter=";")
                escritor.writerow(COLUMNAS)
                for numero, (codigo, *notas) in enumerate(casos, start=inicio):
                    ws[f"A{numero}"] = numero - inicio + 1
                    ws[f"B{numero}"] = f"Estudiante ficticio {numero}"
                    for columna, nota in zip(columnas, notas):
                        ws[f"{columna}{numero}"] = nota
                    escritor.writerow((
                        planilla.name, hoja, numero, anio, 4, "A", codigo, "Verificada" if codigo else "Pendiente",
                    ))
            libro.save(planilla)
            libro.close()
        entradas = (centralizador, boletin, tabla_2024, tabla_2025)
        antes = [ruta.read_bytes() for ruta in entradas]

        salida = StringIO()
        call_command("preparar_csv_evaluacion", str(tabla_2024), str(tabla_2025), stdout=salida)
        self.assertFalse(exportado.exists())
        self.assertIn("2024;3;1;0;1;0", salida.getvalue())
        self.assertIn("2025;3;0;2;0;0", salida.getvalue())
        self.assertIn("6 casos exportables.", salida.getvalue())

        salida_exportada = StringIO()
        call_command(
            "preparar_csv_evaluacion", str(tabla_2024), str(tabla_2025),
            "--salida", str(exportado), stdout=salida_exportada,
        )
        self.assertEqual(salida.getvalue(), salida_exportada.getvalue())
        with exportado.open(encoding="utf-8-sig", newline="") as archivo:
            cabecera, *filas = csv.reader(archivo)
        self.assertEqual(len(filas), 6)
        self.assertEqual(cabecera[-3:], ["T1", "T2", "T3"])
        self.assertEqual([f for f in filas if f[3] == "FICT-COMPARTIDO"], [
            ["2024", "4", "A", "FICT-COMPARTIDO", "0", "20", "25"],
            ["2025", "4", "A", "FICT-COMPARTIDO", "90", "85", "80"],
        ])
        self.assertNotIn("FICT-SIN-T3", {f[3] for f in filas})
        self.assertNotIn("FICT-REPETIDO", {f[3] for f in filas})
        evaluador = Path(__file__).resolve().parents[1] / "scripts" / "evaluar_matematica.py"
        reporte = subprocess.run(
            [sys.executable, "-X", "utf8", str(evaluador), str(exportado), "--umbral", "51", "--demo-ficticia"],
            capture_output=True, encoding="utf-8", check=False,
        )
        self.assertEqual(reporte.returncode, 0, reporte.stderr)
        self.assertIn("excluidos de evaluación: 1", reporte.stdout)
        self.assertIn("Evaluación 2025: 2 casos en total, 1 de bajo rendimiento", reporte.stdout)
        self.assertEqual([ruta.read_bytes() for ruta in entradas], antes)

    @staticmethod
    def crear_planillas(centralizador, boletin):
        libro = Workbook()
        hoja = libro.active
        hoja.title = "CENTRALIZADOR"
        for celda, valor in {
            "W2": 2024, "V5": "Matemática", "X7": "4º", "X9": "A",
            "A13": "N°", "B13": "APELLIDOS Y NOMBRES",
            "J13": "1er TRIMESTRE", "M13": "2do TRIMESTRE", "P13": "3er TRIMESTRE",
            "L14": "NOTA", "O14": "NOTA", "R14": "NOTA",
            "T13": "PROMEDIO CUANTITATIVO ANUAL", "T15": "ANUAL",
            "A16": 1, "B16": "Persona ficticia compartida",
            "A17": 2, "B17": "Persona ficticia pendiente",
        }.items():
            hoja[celda] = valor
        libro.save(centralizador)
        libro.close()

        libro = Workbook()
        portada = libro.active
        portada.title = "CARATULA"
        portada["F13"] = 2025
        hoja = libro.create_sheet("BOLETIN")
        for celda, valor in {
            "Z5": "Matemática", "AB7": "4º", "AB9": "A",
            "A15": "N°", "B15": "APELLIDOS Y NOMBRES",
            "J15": "1er TRIMESTRE", "N15": "2do TRIMESTRE", "R15": "3er TRIMESTRE",
            "L16": "VALORACIÓN CUANTITATIVA", "P16": "VALORACIÓN CUANTITATIVA",
            "T16": "VALORACIÓN CUANTITATIVA", "W15": "PROMEDIO ANUAL", "W16": "ANUAL CUANTITATIVO",
            "A18": 1, "B18": "Persona ficticia compartida",
            "A19": 2, "B19": "Persona ficticia distinta",
            "A20": 3, "B20": "Otra persona ficticia",
        }.items():
            hoja[celda] = valor
        libro.save(boletin)
        libro.close()
