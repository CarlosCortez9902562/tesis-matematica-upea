"""Inferencia portable, sin deserializar objetos Python."""

import hashlib
import json
import math
from decimal import Decimal, InvalidOperation

NIVELES = ["ED", "DA", "DO", "DP"]
NOMBRES = [
    "En desarrollo",
    "Desarrollo aceptable",
    "Desarrollo óptimo",
    "Desarrollo pleno",
]


def nota(x):
    try:
        n = Decimal(str(x).strip().replace(",", "."))
        if n.is_finite() and 0 <= n <= 100 and n == n.quantize(Decimal(".01")):
            return float(n)
    except (InvalidOperation, ValueError):
        pass
    raise ValueError("Usa una nota de 0 a 100, con hasta dos decimales.")


def clase(x):
    return sum(nota(x) >= c for c in (51, 69, 85))


def huella(datos):
    return hashlib.sha256(
        json.dumps(datos, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


def probabilidades(m, t1):
    z = (nota(t1) - m["media"]) / m["escala"]

    def cdf(a):
        return 1 / (1 + math.exp(-max(-700, min(700, a))))

    f = [0] + [cdf(c - m["beta"] * z) for c in m["cortes"]] + [1]
    return [b - a for a, b in zip(f, f[1:])]


def decidir(prob, regla="argmax"):
    """Moda histórica o menor categoría con acumulada >= 0,5 (MAE)."""
    if len(prob) != 4 or any(not math.isfinite(x) or x < 0 for x in prob) or not math.isclose(sum(prob), 1, abs_tol=1e-8):
        raise ValueError("Distribución ordinal inválida.")
    if regla == "argmax":
        return max(range(4), key=lambda i: prob[i])
    if regla == "mediana":
        acumulada = 0.0
        for i, x in enumerate(prob):
            acumulada += x
            if acumulada >= 0.5:
                return i
    raise ValueError("Regla ordinal desconocida.")


def valido(v):
    try:
        m = v.datos
        c = m["cortes"]
        return (
            v.huella == huella(m)
            and m["unidad"] == v.unidad.codigo
            and m["ficticio"] is v.unidad.es_demostracion
            and m["convergencia"] is True
            and m["niveles"] == NIVELES
            and m["predictor"] == "T1"
            and m["objetivo"] == "T2"
            and ((m["version"].startswith("OL1-") and m["decision"] == "argmax")
                 or (m["version"].startswith("OL2-") and m["decision"] == "mediana"))
            and m["prueba"] in (2025, 2026)
            and all(
                type(x) in (float, int) and math.isfinite(x)
                for x in [m["media"], m["escala"], m["beta"], *c]
            )
            and len(c) == 3
            and c[0] < c[1] < c[2]
            and m["escala"] > 0
            and all(
                len(m["distribucion"][s]) == 4 and min(m["distribucion"][s]) >= 1
                for s in ("ajuste", "reserva")
            )
        )
    except (TypeError, ValueError, AttributeError, KeyError, IndexError, OverflowError):
        return False
