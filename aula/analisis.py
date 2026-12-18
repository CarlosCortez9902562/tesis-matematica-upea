"""Ajuste fuera de HTTP. Datos = (gestión, código, T1, T2)."""

from datetime import datetime, timezone

import numpy as np
import pandas as pd
import sklearn
import statsmodels
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    cohen_kappa_score,
    confusion_matrix,
    f1_score,
    mean_absolute_error,
)
from statsmodels.miscmodels.ordinal_model import OrderedModel

from .ordinal import NIVELES, clase, huella, nota, probabilidades, decidir


def entrenar(filas, unidad, prueba=2025, ficticio=False, decision="mediana"):
    if decision not in ("mediana", "argmax"):
        raise ValueError("Regla no reconocida")
    usados = set()
    grupos = [[], []]
    for anio, codigo, t1, t2 in filas:
        if anio > prueba or anio < 2024 or t1 is None or t2 is None:
            continue
        if not codigo or (anio, codigo) in usados:
            raise ValueError("Código vacío o duplicado en una gestión.")
        usados.add((anio, codigo))
        grupos[int(anio == prueba)].append((codigo, nota(t1), clase(t2)))
    a, b = grupos
    reserva = {r[0] for r in b}
    a = sorted(r for r in a if r[0] not in reserva)
    b.sort()

    def matriz(g):
        return np.array([x for _, x, _ in g]), np.array([y for _, _, y in g], dtype=int)

    x, y = matriz(a)
    u, t = matriz(b)
    dist = {
        k: np.bincount(z, minlength=4).tolist()
        for k, z in [("ajuste", y), ("reserva", t)]
    }
    if min(dist["ajuste"]) < 2 or min(dist["reserva"]) < 1 or x.std() < 1e-6:
        raise ValueError(f"Soporte insuficiente o T1 constante. {dist}")
    media, escala = float(x.mean()), float(x.std())
    X = ((x - media) / escala)[:, None]
    U = ((u - media) / escala)[:, None]
    objetivo = pd.Series(
        pd.Categorical([NIVELES[i] for i in y], categories=NIVELES, ordered=True)
    )
    modelo = OrderedModel(objetivo, X, distr="logit")
    ajuste = modelo.fit(method="bfgs", disp=False, maxiter=500)
    if not ajuste.mle_retvals["converged"] or not np.isfinite(ajuste.bse).all():
        raise ValueError("Ajuste inestable. No se genera versión.")
    p = np.asarray(ajuste.params)
    m = dict(
        unidad=unidad,
        ficticio=ficticio,
        prueba=prueba,
        predictor="T1",
        objetivo="T2",
        niveles=NIVELES,
        decision=decision,
        evaluacion_exploratoria=not ficticio,
        distribucion=dist,
        convergencia=True,
        media=media,
        escala=escala,
        beta=float(p[0]),
        cortes=modelo.transform_threshold_params(p)[1:-1].tolist(),
        excluidos_por_codigo=len(grupos[0]) - len(a),
        statsmodels=statsmodels.__version__,
        sklearn=sklearn.__version__,
    )
    P = np.array([probabilidades(m, v) for v in u])
    if not np.allclose(P, modelo.predict(p, exog=U), atol=1e-10, rtol=0):
        raise ValueError("Falló el control de inferencia portable.")
    estimaciones = {
        "ordinal": np.array([decidir(row, decision) for row in P]),
        "persistencia": np.array([clase(v) for v in u]),
        "multinomial": LogisticRegression(max_iter=2000).fit(X, y).predict(U),
    }
    m["metricas"] = {}
    for nombre, z in estimaciones.items():
        m["metricas"][nombre] = dict(
            n=len(t),
            exactitud=float(accuracy_score(t, z)),
            f1_macro=float(f1_score(t, z, average="macro", zero_division=0)),
            error_niveles=float(mean_absolute_error(t, z)),
            kappa_cuadratico=float(cohen_kappa_score(t, z, weights="quadratic")),
            confusion=confusion_matrix(t, z, labels=range(4)).tolist(),
        )
    m["pareadas"] = {}
    ref = estimaciones["ordinal"] == t
    for nombre, z in list(estimaciones.items())[1:]:
        ok = z == t
        m["pareadas"][nombre] = dict(
            solo_ordinal=int(sum(ref & ~ok)),
            solo_comparador=int(sum(ok & ~ref)),
            ambos=int(sum(ok & ref)),
            ninguno=int(sum(~ok & ~ref)),
        )
    m["comparacion_reglas"] = {
        regla: float(mean_absolute_error(t, [decidir(row, regla) for row in P]))
        for regla in ("argmax", "mediana")
    }
    m["version"] = ("OL2-" if decision == "mediana" else "OL1-") + huella(m)[:12]
    m["fecha"] = datetime.now(timezone.utc).isoformat()
    return m
