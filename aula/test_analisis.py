import unittest
from importlib.util import find_spec


@unittest.skipUnless(
    find_spec("statsmodels") and find_spec("sklearn"),
    "Instalar requirements-analisis.txt",
)
class Ajuste(unittest.TestCase):
    def test_particion(self):
        from .analisis import entrenar

        datos = [
            (y, f"{y}-{i}", 30 + (i * 7) % 65, [47, 64, 71, 92][i % 4])
            for i in range(60)
            for y in [2024, 2025]
        ]
        m = entrenar(
            datos
            + [
                (2024, "2025-1", 55, 68),
                (2026, "otro", 57, 67),
                (2024, "sinT2", 77, None),
            ],
            "TEST",
        )
        self.assertEqual(m["excluidos_por_codigo"], 1)
        self.assertEqual(m["distribucion"]["ajuste"], [15] * 4)
        self.assertEqual(m["distribucion"]["reserva"], [15] * 4)
        self.assertEqual(len(m["metricas"]), 3)
        for p in m["pareadas"].values():
            self.assertEqual(sum(p.values()), 60)
        with self.assertRaises(ValueError):
            entrenar(datos + datos, "TEST")
        with self.assertRaises(ValueError):
            entrenar(datos[:5], "TEST")

    def test_decision_niveles(self):
        from .demo import generar
        from .ordinal import probabilidades

        m = generar()
        self.assertTrue(m["convergencia"])
        self.assertGreater(probabilidades(m, 100)[-1], probabilidades(m, 0)[-1])
