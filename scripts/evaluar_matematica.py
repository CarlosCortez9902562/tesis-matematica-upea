"""Evalúa el piloto trimestral o la calificación anual de Matemática."""

import argparse
import csv
import math
from collections import Counter
from pathlib import Path
from statistics import fmean, pstdev


CABECERA = ("Gestión", "Grado", "Paralelo", "Código interno", "T1", "T2", "T3")
CABECERA_ANUAL = (*CABECERA[:4], "T1", "Anual")
CLASES = ("rendimiento suficiente", "bajo rendimiento")
ENTRADAS = ("T1", "T2")
CONFIGURACION_LOGISTICA = {"iteraciones": 1000, "tasa": 0.1, "penalizacion_l2": 0.01}


def numero_finito(texto):
    numero = float(texto)
    if not math.isfinite(numero):
        raise ValueError("se esperaba un número finito")
    return numero


def nota_anual_o_t1(texto):
    try:
        nota = numero_finito(texto)
    except ValueError:
        return None
    return nota if 0 <= nota <= 100 else None


def cargar_csv(archivos, *, modo="trimestral"):
    anual = modo == "anual"
    cabecera = CABECERA_ANUAL if anual else CABECERA
    registros = {}
    origenes = {}
    repetidos = 0
    for archivo in archivos:
        with archivo.open(encoding="utf-8-sig", newline="") as entrada:
            lector = csv.reader(entrada, strict=True)
            if tuple(next(lector, ())) != cabecera:
                raise ValueError(f"{archivo}: encabezado distinto del CSV del modo {modo}")
            for fila in lector:
                origen = f"{archivo}:{lector.line_num}"
                try:
                    gestion, grado, paralelo, codigo, *notas = fila
                    clave = (int(gestion), codigo.strip().upper())
                    if not clave[1] or not paralelo.strip() or len(notas) != len(cabecera) - 4:
                        raise ValueError("fila incompleta o número incorrecto de columnas")
                    convertir = nota_anual_o_t1 if anual else numero_finito
                    registro = (int(grado), paralelo, *map(convertir, notas))
                except ValueError as error:
                    raise ValueError(f"{origen}: {error}") from error
                if clave in registros:
                    if registros[clave] != registro:
                        raise ValueError(
                            f"registros contradictorios para la misma gestión y código en "
                            f"{origenes[clave]} y {origen}"
                        )
                    repetidos += 1
                else:
                    registros[clave] = registro
                    origenes[clave] = origen
    return registros, repetidos


def preparar_particion(registros, gestion, umbral, excluidos, *, modo="trimestral"):
    entradas, clases = [], []
    for (anio, codigo), (_, _, *notas) in sorted(registros.items()):
        if anio != gestion or codigo in excluidos:
            continue
        *predictores, resultado = notas
        if modo == "anual" and (resultado is None or predictores[0] is None):
            continue
        entradas.append(tuple(predictores))
        clases.append(int(resultado < umbral))
    return entradas, clases


def sigmoide(valor):
    exponencial = math.exp(-abs(valor))
    return 1 / (1 + exponencial) if valor >= 0 else exponencial / (1 + exponencial)


def puntaje_logistico(intercepto, pesos, entradas):
    puntaje = intercepto
    for peso, entrada in zip(pesos, entradas):
        puntaje += peso * entrada
    return puntaje


def estandarizar(fila, medias, escalas):
    return tuple((valor - media) / escala for valor, media, escala in zip(fila, medias, escalas))


def ajustar_logistica(entrenamiento, clases):
    columnas = tuple(zip(*entrenamiento))
    medias = tuple(map(fmean, columnas))
    escalas = tuple(pstdev(columna) or 1 for columna in columnas)
    filas = [estandarizar(fila, medias, escalas) for fila in entrenamiento]
    # Descenso de gradiente por lote con penalización L2 en los coeficientes.
    intercepto = 0.0
    pesos = [0.0] * len(medias)
    tasa = CONFIGURACION_LOGISTICA["tasa"]
    penalizacion = CONFIGURACION_LOGISTICA["penalizacion_l2"]
    for _ in range(CONFIGURACION_LOGISTICA["iteraciones"]):
        gradiente = 0.0
        gradientes = [0.0] * len(pesos)
        for fila, clase in zip(filas, clases):
            error = sigmoide(puntaje_logistico(intercepto, pesos, fila)) - clase
            gradiente += error
            for i, entrada in enumerate(fila):
                gradientes[i] += error * entrada
        intercepto -= tasa * gradiente / len(filas)
        for i, delta in enumerate(gradientes):
            pesos[i] -= tasa * (delta / len(filas) + penalizacion * pesos[i])
    return {"medias": list(medias), "escalas": list(escalas), "intercepto": intercepto, "pesos": pesos}


def puntaje_modelo(modelo, fila):
    entradas = estandarizar(fila, modelo["medias"], modelo["escalas"])
    return puntaje_logistico(modelo["intercepto"], modelo["pesos"], entradas)


def probabilidad_logistica(modelo, fila):
    return sigmoide(puntaje_modelo(modelo, fila))


def predecir_logistica(entrenamiento, clases, evaluacion, corte_alerta=0.5):
    modelo = ajustar_logistica(entrenamiento, clases)
    corte_logit = math.log(corte_alerta) - math.log1p(-corte_alerta)
    return [int(puntaje_modelo(modelo, fila) >= corte_logit) for fila in evaluacion]


def mostrar_metricas(nombre, reales, predicciones):
    conteo = Counter(zip(reales, predicciones))
    vn, fp, fn, vp = (conteo[0, 0], conteo[0, 1], conteo[1, 0], conteo[1, 1])
    precision = vp / (vp + fp) if vp + fp else 0
    sensibilidad = vp / (vp + fn)
    f1 = 2 * vp / (2 * vp + fp + fn)
    print(f"\n{nombre}")
    print(f"  Matriz [[VN, FP], [FN, VP]]: [[{vn}, {fp}], [{fn}, {vp}]]")
    print(f"  Precisión de bajo rendimiento: {precision:.3f}" + (" (sin positivos predichos)" if not vp + fp else ""))
    print(f"  Sensibilidad de bajo rendimiento: {sensibilidad:.3f}")
    print(f"  F1 de bajo rendimiento: {f1:.3f}")


def evaluar(args):
    anual = args.modo == "anual"
    registros, repetidos = cargar_csv(args.csv, modo=args.modo)
    gestiones = sorted({anio for anio, _ in registros})
    if anual:
        sin_etiqueta = Counter(anio for (anio, _), registro in registros.items() if registro[-1] is None)
        for anio in gestiones:
            print(f"Gestión {anio}: {sin_etiqueta[anio]} registros sin etiqueta anual.")
    if len(gestiones) < 2:
        raise ValueError(f"se requieren al menos dos gestiones con datos; encontradas: {gestiones}")
    anterior = args.entrenamiento if args.entrenamiento is not None else gestiones[0]
    posterior = args.evaluacion if args.evaluacion is not None else gestiones[-1]
    if anterior not in gestiones or posterior not in gestiones or anterior >= posterior:
        raise ValueError(f"seleccione una gestión de entrenamiento anterior a la de evaluación entre {gestiones}")

    codigos_entrenamiento = {codigo for anio, codigo in registros if anio == anterior}
    codigos_evaluacion = {codigo for anio, codigo in registros if anio == posterior}
    compartidos = codigos_entrenamiento & codigos_evaluacion
    x_entrena, y_entrena = preparar_particion(registros, anterior, args.umbral, set(), modo=args.modo)
    x_evalua, y_evalua = preparar_particion(registros, posterior, args.umbral, compartidos, modo=args.modo)
    print("Demostración con datos ficticios" if args.demo_ficticia else "Evaluación exploratoria local")
    print(f"Entradas: {ENTRADAS[0] if anual else ', '.join(ENTRADAS)}")
    if anual:
        print("Criterio anual: clase 1 de 0 a menos de 51, clase 0 de 51 a 100.")
    else:
        print(f"Umbral provisional: {args.umbral:g}. Bajo rendimiento si T3 < {args.umbral:g}.")
    print(f"Copias idénticas descartadas: {repetidos}")
    print(f"Códigos compartidos conservados en entrenamiento y excluidos de evaluación: {len(compartidos)}")
    for nombre, anio, clases in (("Entrenamiento", anterior, y_entrena), ("Evaluación", posterior, y_evalua)):
        print(
            f"{nombre} {anio}: {len(clases)} casos en total, "
            f"{clases.count(1)} de bajo rendimiento y {clases.count(0)} de rendimiento suficiente."
        )
    for nombre, anio, clases in (("entrenamiento", anterior, y_entrena), ("evaluación", posterior, y_evalua)):
        faltantes = [etiqueta for clase, etiqueta in enumerate(CLASES) if clase not in clases]
        if faltantes:
            raise ValueError(
                f"entrenamiento bloqueado: faltan casos de {', '.join(faltantes)} "
                f"en {nombre} {anio} tras aplicar la partición"
            )

    mayoritaria = int(y_entrena.count(1) > y_entrena.count(0))
    print(f"Corte de alerta de la regresión logística: {args.corte_alerta:g}.")
    print(f"Clase de la línea base: {CLASES[mayoritaria]} (desempate a favor de rendimiento suficiente).")
    mostrar_metricas(
        "Regresión logística", y_evalua,
        predecir_logistica(x_entrena, y_entrena, x_evalua, args.corte_alerta),
    )
    mostrar_metricas("Línea base mayoritaria", y_evalua, [mayoritaria] * len(y_evalua))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", nargs="+", type=Path)
    parser.add_argument("--modo", choices=("trimestral", "anual"), default="trimestral")
    parser.add_argument("--umbral", type=numero_finito, help="Obligatorio en el piloto trimestral.")
    parser.add_argument("--corte-alerta", type=numero_finito, default=0.5, help="Probabilidad de alerta, entre 0 y 1.")
    parser.add_argument("--entrenamiento", type=int, help="Por omisión, la gestión más antigua.")
    parser.add_argument("--evaluacion", type=int, help="Por omisión, la gestión más reciente.")
    parser.add_argument("--demo-ficticia", action="store_true", help="Identifica el reporte como demostración ficticia.")
    args = parser.parse_args()
    if args.modo == "anual":
        if args.umbral not in (None, 51):
            parser.error("el criterio anual fija el umbral en 51")
        args.umbral = 51
    elif args.umbral is None:
        parser.error("--umbral es obligatorio en modo trimestral")
    if not 0 < args.corte_alerta < 1:
        parser.error("--corte-alerta debe ser mayor que 0 y menor que 1")
    try:
        evaluar(args)
    except (OSError, ValueError, csv.Error) as error:
        parser.exit(2, f"Error: {error}\n")


if __name__ == "__main__":
    main()
