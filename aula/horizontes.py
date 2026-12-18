"""Estimaciones de los cierres pendientes. Los modelos se ajustan fuera de Django HTTP."""

from math import exp
from .ordinal import NIVELES, NOMBRES, huella, decidir, probabilidades

DESTINOS = {"t2": "T2", "t3": "T3", "anual": "Nota final"}


def calcular(modelo, entradas):
    z = [
        (x - m) / s
        for x, m, s in zip(entradas, modelo["media"], modelo["escala"], strict=True)
    ]

    def producto(coef):
        return sum(a * b for a, b in zip(coef, z, strict=True))

    puntos = max(0, min(100, modelo["intercepto"] + producto(modelo["pendientes"])))
    prob = []
    if modelo.get("ordinal"):
        efecto = producto(modelo["beta"])
        f = (
            [0]
            + [1 / (1 + exp(max(-700, min(700, efecto - c)))) for c in modelo["cortes"]]
            + [1]
        )
        prob = [b - a for a, b in zip(f, f[1:])]
    return round(puntos, 2), prob


def generar(registro, version):
    from .models import Proyeccion
    if registro.t1 is None or registro.t3 is not None or registro.anual is not None:
        return
    entradas = [float(registro.t1)]
    if registro.t2 is not None:
        entradas.append(float(registro.t2))
    corte = len(entradas)
    for destino in DESTINOS:
        modelo = version.datos.get("horizontes", {}).get(f"{corte}-{destino}")
        if (
            not modelo
            or "pendientes" not in modelo
            or getattr(registro, destino) is not None
        ):
            continue
        puntos, prob = calcular(modelo, entradas)
        if destino == "t2" and version.datos.get("decision") == "mediana":
            prob = probabilidades(version.datos, entradas[0])
        Proyeccion.objects.get_or_create(
            clave=huella([registro.pk, version.pk, destino, entradas]),
            defaults=dict(
                registro=registro,
                version=version,
                destino=destino,
                corte=corte,
                entradas=entradas,
                puntos=puntos,
                probabilidades=prob,
            ),
        )


def presentar(r, v):
    lista = []
    registros = list(r.proyecciones.select_related("version").order_by("-fecha"))
    for destino, titulo in DESTINOS.items():
        observado = getattr(r, destino)
        candidatos = [
            p
            for p in registros
            if p.destino == destino
            and p.version == v
            and p.entradas
            == [float(x) for x in [r.t1, r.t2][: p.corte] if x is not None]
        ]
        p = candidatos[0] if candidatos else None
        if (
            p
            and observado is None
            and r.t2 is not None
            and destino != "t2"
            and p.corte == 1
        ):
            p = None
        if r.t1 is None:
            motivo = "Falta registrar T1"
        elif observado is not None:
            motivo = "El periodo ya tiene nota oficial."
        elif not v:
            motivo = "Sin modelo autorizado para este curso y gestión."
        else:
            motivo = "Faltan datos evaluados para este objetivo y corte."
        if not p and destino == "t2" and getattr(r, "pred", None):
            p = r.pred
        if not p and destino == "t2" and v and r.t1 is not None:
            p = r.estimaciones.filter(version=v, t1=r.t1).first()
        prob = p.probabilidades if p else []
        barras = [
            (k, n, round(a * 100, 2), str(round(a * 100, 2)))
            for k, n, a in zip(NIVELES, NOMBRES, prob)
        ]
        lista.append(
            dict(
                titulo=titulo,
                destino=destino,
                oficial=observado,
                pronostico=p,
                motivo=motivo,
                barras=barras,
                nivel=NIVELES[decidir(prob, p.version.datos.get("decision", "argmax"))] if prob else "",
                regla=p.version.datos.get("decision", "argmax") if p else "",
            )
        )
    r.paneles = lista
    r.historia = registros
    r.historia_ordinal = list(r.estimaciones.select_related("version").order_by("-fecha"))
    return r
