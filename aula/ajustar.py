from collections import Counter
from random import Random
import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.metrics import (
    mean_absolute_error,
    root_mean_squared_error,
    f1_score,
    confusion_matrix,
    cohen_kappa_score,
)
from statsmodels.miscmodels.ordinal_model import OrderedModel
from .ordinal import NIVELES, clase, huella, decidir
from .horizontes import calcular
from .analisis import entrenar


def sinteticos():
    rng = Random(701)
    for y in [2024, 2025, 2026]:
        for i in range(320):
            t1 = rng.randint(28, 100)
            t2 = min(100, max(0, round(0.92 * t1 + 6 + rng.gauss(0, 11))))
            t3 = min(100, max(0, round(0.46 * t1 + 0.48 * t2 + 5 + rng.gauss(0, 10))))
            yield dict(
                gestion=y,
                codigo=f"{y}-{i}",
                t1=t1,
                t2=t2,
                t3=t3,
                anual=round((t1 + t2 + t3) / 3),
                grupo=f"{4 + i % 2}A",
            )


def nivel_metricas(real, pred):
    return dict(
        f1_macro=float(
            f1_score(real, pred, average="macro", labels=range(4), zero_division=0)
        ),
        kappa=float(
            cohen_kappa_score(real, pred, weights="quadratic", labels=range(4))
        ),
        matriz=confusion_matrix(real, pred, labels=range(4)).tolist(),
    )


def evaluar(datos, objetivo, corte, prueba):
    campos = ["t1", "t2"][:corte]
    validas = [
        r
        for r in datos
        if 2024 <= r["gestion"] <= prueba
        and all(r[k] is not None for k in [*campos, objetivo])
    ]
    b = [r for r in validas if r["gestion"] == prueba]
    ids = {r["codigo"] for r in b}
    a = [r for r in validas if r["gestion"] < prueba and r["codigo"] not in ids]
    m = dict(
        ajuste=len(a),
        reserva=len(b),
        excluidas=len(validas) - len(a) - len(b),
        cobertura=dict(Counter(f"{r['gestion']}-{r['grupo']}" for r in validas)),
        prueba=prueba,
        ordinal=False,
    )
    if len(a) < 20 or len(b) < 10:
        return dict(m, motivo="Menos de 20 pares de ajuste o 10 de prueba.")

    def separar(g):
        return np.array([[float(r[k]) for k in campos] for r in g]), np.array(
            [float(r[objetivo]) for r in g]
        )

    x, y = separar(a)
    u, t = separar(b)
    if np.linalg.matrix_rank(x - x.mean(0)) != corte:
        return dict(m, motivo="Sin variación independiente.")
    media, escala = x.mean(0), x.std(0)
    X, U = (x - media) / escala, (u - media) / escala
    reg = LinearRegression().fit(X, y)
    pred = reg.predict(U).clip(0, 100)
    m.update(
        media=media.tolist(),
        escala=escala.tolist(),
        intercepto=float(reg.intercept_),
        pendientes=reg.coef_.tolist(),
    )

    def puntos(z):
        return dict(
            mae=float(mean_absolute_error(t, z)),
            rmse=float(root_mean_squared_error(t, z)),
        )

    m.update(lineal=puntos(pred), referencia=puntos(u[:, -1]))
    m["por_curso"] = {}
    for grupo in sorted({r["grupo"] for r in b}):
        ix = np.array([r["grupo"] == grupo for r in b])
        if ix.sum() >= 10:

            def sub(z):
                return dict(
                    mae=float(mean_absolute_error(t[ix], z[ix])),
                    rmse=float(root_mean_squared_error(t[ix], z[ix])),
                )

            m["por_curso"][grupo] = dict(
                n=int(ix.sum()), modelo=sub(pred), referencia=sub(u[:, -1])
            )
    Y, T = [np.array([clase(z) for z in l]) for l in (y, t)]
    m["clases"] = [np.bincount(z, minlength=4).tolist() for z in (Y, T)]
    if min(m["clases"][0]) >= 2 and min(m["clases"][1]) >= 1:
        categorias = pd.Series(
            pd.Categorical.from_codes(Y, categories=NIVELES, ordered=True)
        )
        modelo = OrderedModel(categorias, X, distr="logit")
        res = modelo.fit(method="bfgs", disp=False, maxiter=500)
        if res.mle_retvals["converged"] and np.isfinite(res.bse).all():
            p = modelo.predict(res.params, exog=U)
            m.update(
                ordinal=True,
                beta=res.params.iloc[:corte].tolist(),
                cortes=modelo.transform_threshold_params(res.params)[1:-1].tolist(),
                niveles=nivel_metricas(T, [decidir(row, "mediana") for row in p]),
                decision="mediana",
                persistencia=nivel_metricas(T, [clase(v) for v in u[:, -1]]),
            )
            if not np.allclose([calcular(m, row)[1] for row in u], p):
                raise ValueError("Inconsistencia ordinal")
    if not m["ordinal"]:
        m["limitacion"] = "Clases insuficientes o ajuste ordinal inestable."
    return m


def paquete(datos, unidad, prueba, ficticio=False):
    if len({(r["gestion"], r["codigo"]) for r in datos}) != len(datos):
        raise ValueError("Matrícula duplicada.")
    modelos = {
        f"{k}-{obj}": evaluar(datos, obj, k, prueba)
        for k, metas in [(1, ["t2", "t3", "anual"]), (2, ["t3", "anual"])]
        for obj in metas
    }
    pares = [(r["gestion"], r["codigo"], r["t1"], r["t2"]) for r in datos]
    try:
        m = entrenar(pares, unidad, prueba, ficticio)
    except ValueError as e:
        m = dict(unidad=unidad, ficticio=ficticio, prueba=prueba, limitacion=str(e))
    m.update(horizontes=modelos)
    if m.get("convergencia"):
        m["version"] = "OL2-" + huella(m)[:12]
    else:
        m["version"] = "SIN-AJUSTE-" + huella(m)[:12]
    return m
