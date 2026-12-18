import csv
import io
import subprocess
import sys
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

from scripts.evaluar_matematica import CABECERA, CABECERA_ANUAL, main


RAIZ = Path(__file__).resolve().parent
SCRIPT = RAIZ / "scripts" / "evaluar_matematica.py"
DATOS = SCRIPT.parent / "datos_ficticios"


class EvaluarMatematicaTests(unittest.TestCase):
    def test_anual_sin_etiqueta_y_bloqueo_por_una_sola_clase_de_entrenamiento(self):
        entrada = io.StringIO(newline="")
        escritor = csv.writer(entrada)
        escritor.writerow(CABECERA_ANUAL)
        escritor.writerows((
            (2024, 4, "A", "FICT-01", 0, 51),
            (2024, 4, "A", "FICT-02", 60, ""),
            (2024, 4, "A", "FICT-03", 70, 101),
            (2025, 4, "A", "FICT-04", 42, 50),
            (2025, 4, "A", "FICT-05", 62, 51),
        ))
        entrada.seek(0)
        salida, errores = io.StringIO(), io.StringIO()
        with (
            patch.object(sys, "argv", [str(SCRIPT), "anual.csv", "--modo", "anual"]),
            patch.object(Path, "open", return_value=entrada),
            patch("scripts.evaluar_matematica.predecir_logistica") as entrenar,
            patch.object(sys, "stdout", salida),
            redirect_stderr(errores),
            self.assertRaises(SystemExit) as estado,
        ):
            main()
        self.assertEqual(estado.exception.code, 2)
        self.assertIn("Gestión 2024: 2 registros sin etiqueta anual.", salida.getvalue())
        self.assertIn("Entrenamiento 2024: 1 casos en total, 0 de bajo rendimiento", salida.getvalue())
        self.assertIn("entrenamiento bloqueado", errores.getvalue())
        self.assertNotIn("Corte de alerta", salida.getvalue())
        entrenar.assert_not_called()

    def test_demo_excluye_codigo_compartido_y_reporta_ambas_matrices(self):
        resultado = subprocess.run(
            [
                sys.executable, "-X", "utf8", str(SCRIPT),
                str(DATOS / "matematica_2024.csv"), str(DATOS / "matematica_2025.csv"),
                "--umbral", "51", "--demo-ficticia",
            ],
            capture_output=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        self.assertIn("Códigos compartidos conservados en entrenamiento y excluidos de evaluación: 1", resultado.stdout)
        self.assertIn("Entrenamiento 2024: 8 casos en total, 3 de bajo rendimiento", resultado.stdout)
        self.assertIn("Evaluación 2025: 6 casos en total, 3 de bajo rendimiento", resultado.stdout)
        self.assertIn(
            "Regresión logística\n  Matriz [[VN, FP], [FN, VP]]: [[3, 0], [1, 2]]",
            resultado.stdout,
        )
        self.assertIn(
            "Línea base mayoritaria\n  Matriz [[VN, FP], [FN, VP]]: [[3, 0], [3, 0]]",
            resultado.stdout,
        )

    def test_rechaza_filas_contradictorias_para_misma_gestion_y_codigo(self):
        entrada = io.StringIO(newline="")
        escritor = csv.writer(entrada)
        escritor.writerow(CABECERA)
        escritor.writerows((
            (2024, 4, "A", "FICT-01", 0, 22, 31),
            (2024, 4, "A", "FICT-01", 0, 22, 90),
        ))
        entrada.seek(0)

        errores = io.StringIO()
        with (
            patch.object(sys, "argv", [str(SCRIPT), "conflicto.csv", "--umbral", "51"]),
            patch.object(Path, "open", return_value=entrada),
            redirect_stderr(errores),
            self.assertRaises(SystemExit) as salida,
        ):
            main()

        self.assertEqual(salida.exception.code, 2)
        self.assertIn("registros contradictorios para la misma gestión y código", errores.getvalue())
        self.assertIn("conflicto.csv:2 y conflicto.csv:3", errores.getvalue())
