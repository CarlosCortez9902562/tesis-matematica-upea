"""Guarda o consulta el modelo anual ajustado con la demostración ficticia."""

import argparse
import hashlib
import json
import math
from pathlib import Path

from .evaluar_matematica import (
    CONFIGURACION_LOGISTICA, ajustar_logistica, cargar_csv, nota_anual_o_t1,
    preparar_particion, probabilidad_logistica,
)


DATOS = Path(__file__).with_name("datos_ficticios") / "evaluacion_anual_FICTICIA.csv"
RUTA_MODELO = Path(__file__).resolve().parents[1] / "academico" / "datos" / "modelo_anual_demo.json"
GESTION = 2025
UMBRAL_ANUAL = 51
CORTE_ALERTA = 0.20


def ajustar_demo():
    registros, repetidos = cargar_csv([DATOS], modo="anual")
    entradas, clases = preparar_particion(registros, GESTION, UMBRAL_ANUAL, set(), modo="anual")
    if repetidos or len(clases) != 60 or sum(clases) != 15:
        raise ValueError("La demostración requiere 60 casos de 2025 y 15 notas anuales inferiores a 51.")
    return {
        "version": 1,
        "datos_ficticios": True,
        "gestion_entrenamiento": GESTION,
        "total_entrenamiento": len(clases),
        "casos_bajo_rendimiento": sum(clases),
        "sha256_csv_normalizado": hashlib.sha256(DATOS.read_text(encoding="utf-8-sig").encode()).hexdigest(),
        "entradas": ["T1"],
        "umbral_anual": UMBRAL_ANUAL,
        "corte_alerta": CORTE_ALERTA,
        "configuracion_ajuste": CONFIGURACION_LOGISTICA,
        "modelo": ajustar_logistica(entradas, clases),
    }


def cargar_modelo(ruta=RUTA_MODELO):
    try:
        with Path(ruta).open(encoding="utf-8") as archivo:
            demo = json.load(archivo)
        if (
            demo["version"] != 1 or demo["datos_ficticios"] is not True
            or demo["entradas"] != ["T1"] or demo["gestion_entrenamiento"] != GESTION
            or demo["umbral_anual"] != UMBRAL_ANUAL or demo["corte_alerta"] != CORTE_ALERTA
        ):
            return None
        modelo = demo["modelo"]
        for campo in ("medias", "escalas", "pesos"):
            if not isinstance(modelo[campo], list) or len(modelo[campo]) != 1:
                return None
        parametros = [modelo["intercepto"], *(modelo[campo][0] for campo in ("medias", "escalas", "pesos"))]
        if any(type(valor) not in (float, int) or not math.isfinite(valor) for valor in parametros):
            return None
        return demo if modelo["escalas"][0] > 0 else None
    except (OSError, KeyError, ValueError, TypeError, OverflowError):
        return None


def predecir_demo(demo, t1):
    probabilidad = probabilidad_logistica(demo["modelo"], (t1,))
    return {"probabilidad": probabilidad, "alcanza_corte": probabilidad >= demo["corte_alerta"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    comandos = parser.add_subparsers(dest="comando", required=True)
    guardar = comandos.add_parser("guardar")
    guardar.add_argument("--salida", type=Path, default=RUTA_MODELO)
    predecir = comandos.add_parser("predecir")
    predecir.add_argument("--t1", required=True)
    predecir.add_argument("--modelo", type=Path, default=RUTA_MODELO)
    args = parser.parse_args()
    if args.comando == "guardar":
        demo = ajustar_demo()
        with args.salida.open("x", encoding="utf-8", newline="\n") as archivo:
            json.dump(demo, archivo, indent=2, allow_nan=False)
            archivo.write("\n")
    else:
        t1 = nota_anual_o_t1(args.t1)
        if t1 is None:
            parser.error("T1 debe estar entre 0 y 100.")
        demo = cargar_modelo(args.modelo)
        if demo is None:
            parser.exit(2, "Predicción pendiente\n")
        print(json.dumps(predecir_demo(demo, t1), allow_nan=False))


if __name__ == "__main__":
    main()
