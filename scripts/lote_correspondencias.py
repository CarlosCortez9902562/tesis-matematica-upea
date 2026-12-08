"""Prepara propuestas de identidad y aplica aprobaciones explícitas a copias locales."""

import argparse
import csv
import os
import re
import sys
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from hashlib import sha256
from pathlib import Path
from unicodedata import normalize
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.test_settings")
import django

django.setup()

from django.db import connection, transaction
from openpyxl import load_workbook

from academico.correspondencias import COLUMNAS, ESTADOS_VERIFICADOS, clasificar_correspondencias
from academico.importacion_matematica import localizar_filas_xlsx
from academico.models import Estudiante


ARCHIVO, HOJA, FILA, GESTION, GRADO, PARALELO, CODIGO, ESTADO = COLUMNAS
REVISION = (
    "Tabla auxiliar", "Huella de tabla", "Huella del XLSX", *COLUMNAS, "Nombre para revisión",
    "Tres trimestres numéricos", "Coincidencias exactas en otra gestión",
    "Ubicaciones de coincidencias exactas", "Variantes posibles", "Motivo", "Aprobar",
)


def leer_csv(ruta, separador=";"):
    with ruta.open(encoding="utf-8-sig", newline="") as archivo:
        return list(csv.DictReader(archivo, delimiter=separador))


def escribir_csv(ruta, columnas, filas):
    with ruta.open("x", encoding="utf-8-sig", newline="") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=columnas, delimiter=";")
        escritor.writeheader()
        escritor.writerows(filas)


def huella(ruta):
    with ruta.open("rb") as archivo:
        return sha256(archivo.read()).hexdigest()


def normalizar(nombre):
    letras = (c for c in normalize("NFD", nombre.upper()) if not "\u0300" <= c <= "\u036f")
    return " ".join("".join(letras).split())


def referencia(tabla, fila):
    return ((tabla.parent / fila[ARCHIVO]).resolve(), fila[HOJA], int(fila[FILA]))


def inventariar(libros):
    personas = {}
    for ruta in sorted(set(libros)):
        with ruta.open("rb") as archivo:
            ubicaciones = localizar_filas_xlsx(archivo)
            archivo.seek(0)
            libro = load_workbook(archivo, read_only=True, data_only=True, keep_links=False)
            try:
                for hoja in {h for h, _ in ubicaciones}:
                    for numero, (nombre,) in enumerate(
                        libro[hoja].iter_rows(min_col=2, max_col=2, values_only=True), start=1,
                    ):
                        if (hoja, numero) in ubicaciones and isinstance(nombre, str):
                            grupo, codigo, notas = ubicaciones[hoja, numero]
                            personas[ruta, hoja, numero] = (
                                grupo, nombre.strip(), codigo, {"T1", "T2", "T3"} <= notas.keys(),
                            )
            finally:
                libro.close()
    return personas


def codigos_base():
    if connection.vendor != "postgresql":
        raise ValueError("La reserva de códigos requiere la base habitual PostgreSQL en modo de solo lectura.")
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
        return {codigo.strip().upper() for codigo in Estudiante.objects.values_list("codigo", flat=True)}


def son_variantes(a, b):
    palabras_a, palabras_b = set(a.split()), set(b.split())
    return len(palabras_a & palabras_b) >= 2 and (
        palabras_a == palabras_b or SequenceMatcher(None, a, b, autojunk=False).ratio() >= 0.88
    )


def proponer(args):
    tablas = {ruta.resolve(): leer_csv(ruta) for ruta in args.tablas}
    objetivos = [(tabla, fila, referencia(tabla, fila)) for tabla, filas in tablas.items() for fila in filas]
    if len({ref for _, _, ref in objetivos}) != len(objetivos):
        raise ValueError("Hay referencias repetidas en las tablas de trabajo.")
    personas = inventariar([r.resolve() for r in args.libros] + [ref[0] for _, _, ref in objetivos])
    por_nombre = defaultdict(list)
    reservados = codigos_base()
    for ref, (_, nombre, codigo, _) in personas.items():
        por_nombre[normalizar(nombre)].append(ref)
        if codigo:
            reservados.add(codigo)

    for ruta in args.reservas.rglob("*.csv"):
        with ruta.open(encoding="utf-8-sig", newline="") as archivo:
            cabecera = archivo.readline()
        for fila in leer_csv(ruta, ";" if ";" in cabecera else ","):
            for campo in (CODIGO, "Código interno", "Código disponible"):
                if fila.get(campo):
                    reservados.add(fila[campo].strip().upper())

    confirmados = defaultdict(set)
    nombres_por_codigo = defaultdict(set)
    asignados_por_nombre = defaultdict(set)
    for tabla, fila, ref in objetivos:
        codigo = fila[CODIGO].strip().upper()
        if codigo:
            reservados.add(codigo)
        if ref not in personas:
            continue
        nombre = normalizar(personas[ref][1])
        if codigo:
            asignados_por_nombre[nombre].add(codigo)
            nombres_por_codigo[codigo].add(nombre)
            if fila[ESTADO].strip().casefold() in ESTADOS_VERIFICADOS:
                confirmados[nombre].add(codigo)

    for _, nombre, codigo, _ in personas.values():
        if codigo:
            nombres_por_codigo[codigo].add(normalizar(nombre))
            asignados_por_nombre[normalizar(nombre)].add(codigo)

    huellas = {tabla: huella(tabla) for tabla in tablas}
    huellas_xlsx = {ruta: huella(ruta) for ruta in {ref[0] for _, _, ref in objetivos} if ruta.is_file()}
    propuestas = {}
    lotes = []
    conteos = defaultdict(Counter)
    libres = (f"MAT-{numero:04d}" for numero in range(1, 10000) if f"MAT-{numero:04d}" not in reservados)
    for tabla, fila, ref in objetivos:
        registro = personas.get(ref)
        grupo = tuple(int(fila[campo]) if campo != PARALELO else fila[campo].upper() for campo in (GESTION, GRADO, PARALELO))
        conteo = conteos[grupo[0]]
        codigo, estado = fila[CODIGO], fila[ESTADO].strip().casefold()
        nombre = registro[1] if registro else ""
        clave = normalizar(nombre)
        completa = bool(registro and registro[3])
        exactas = [r for r in por_nombre[clave] if personas[r][0][0] != grupo[0]]
        variantes = sum(
            len(refs) for otro, refs in por_nombre.items() if clave and otro != clave and son_variantes(clave, otro)
        )
        homonimo = any(n > 1 for n in Counter(personas[r][0][0] for r in por_nombre[clave]).values())
        conflicto = len(asignados_por_nombre[clave]) > 1 or any(
            len(nombres_por_codigo[c]) > 1 for c in asignados_por_nombre[clave]
        )
        conteo["total"] += 1
        conteo["completas"] += completa
        if estado in ESTADOS_VERIFICADOS:
            motivo = "Verificada existente, conservada"
            conteo["verificadas_conservadas"] += 1
        elif codigo.strip():
            motivo = "Asignación pendiente existente, conservada"
            conteo["revision_individual"] += 1
        elif not registro or registro[0] != grupo or not clave or estado != "pendiente":
            motivo = "Referencia o estado requiere revisión"
            conteo["revision_individual"] += 1
        elif homonimo or variantes or conflicto or (asignados_por_nombre[clave] and not confirmados[clave]):
            motivos = []
            if homonimo:
                motivos.append("homónimo")
            if variantes:
                motivos.append("variante posible")
            if conflicto:
                motivos.append("conflicto de asignación")
            if asignados_por_nombre[clave] and not confirmados[clave]:
                motivos.append("código previo sin confirmar")
            motivo = "Revisión individual: " + ", ".join(motivos)
            conteo["revision_individual"] += 1
        elif confirmados[clave]:
            (codigo,) = confirmados[clave]
            motivo = "Reutilizar código confirmado por coincidencia exacta y única"
            conteo["filas_reutilizadas"] += 1
        elif clave in propuestas:
            codigo = propuestas[clave]
            motivo = "Reutilizar propuesta del lote por coincidencia exacta y única"
            conteo["filas_reutilizadas"] += 1
        else:
            codigo = next(libres, None)
            if codigo is None:
                raise ValueError("No quedan códigos MAT de cuatro cifras disponibles.")
            propuestas[clave] = codigo
            motivo = "Código nuevo; coincidencia exacta entre gestiones" if exactas else "Código nuevo; registro único"
            conteo["codigos_nuevos"] += 1
        lotes.append({
            "Tabla auxiliar": str(tabla), "Huella de tabla": huellas[tabla],
            "Huella del XLSX": huellas_xlsx.get(ref[0], ""), **fila, CODIGO: codigo,
            "Nombre para revisión": nombre, "Tres trimestres numéricos": "Sí" if completa else "No",
            "Coincidencias exactas en otra gestión": len(exactas),
            "Ubicaciones de coincidencias exactas": " | ".join(
                f"{personas[r][0][0]} {personas[r][0][1]}{personas[r][0][2]} · {r[0].name} · {r[1]} · fila {r[2]}"
                for r in exactas
            ),
            "Variantes posibles": variantes,
            "Motivo": motivo, "Aprobar": "",
        })
    lotes.sort(key=lambda r: (r["Tres trimestres numéricos"] != "Sí", r[GESTION], int(r[FILA])))
    escribir_csv(args.salida, REVISION, lotes)
    for gestion, conteo in sorted(conteos.items()):
        campos = ("total", "completas", "verificadas_conservadas", "codigos_nuevos", "filas_reutilizadas", "revision_individual")
        print(gestion, *(f"{campo}={conteo[campo]}" for campo in campos))


def aplicar(args):
    revision = leer_csv(args.revision)
    if not revision or set(revision[0]) != set(REVISION):
        raise ValueError("La tabla de revisión está vacía o tiene columnas incorrectas.")
    por_tabla = defaultdict(list)
    for fila in revision:
        if normalizar(fila["Aprobar"]) not in ("", "SI", "NO"):
            raise ValueError("La columna Aprobar admite Sí, No o vacío.")
        por_tabla[Path(fila["Tabla auxiliar"]).resolve()].append(fila)
    destino = args.destino.resolve()
    salidas = {tabla: destino / f"{tabla.stem}_{args.sufijo}.csv" for tabla in por_tabla}
    if len(set(salidas.values())) != len(salidas) or any(ruta.exists() for ruta in salidas.values()):
        raise ValueError("Las rutas de las copias deben ser nuevas y distintas.")

    copias = {}
    aprobadas = Counter()
    huellas_xlsx = {}
    for tabla, filas_revision in por_tabla.items():
        if {fila["Huella de tabla"] for fila in filas_revision} != {huella(tabla)}:
            raise ValueError("Cambió una tabla de origen. Genere una revisión actualizada.")
        filas = leer_csv(tabla)
        por_ref = {referencia(tabla, fila): fila for fila in filas}
        aprobadas_ref = set()
        for revision_fila in filas_revision:
            if normalizar(revision_fila["Aprobar"]) != "SI":
                continue
            ref = referencia(tabla, revision_fila)
            fila = por_ref.get(ref)
            if fila is None or ref in aprobadas_ref or any(
                fila[campo] != revision_fila[campo] for campo in (GESTION, GRADO, PARALELO, ESTADO)
            ):
                raise ValueError("Una aprobación tiene una referencia duplicada o distinta del origen.")
            if ref[0] not in huellas_xlsx:
                huellas_xlsx[ref[0]] = huella(ref[0])
            if revision_fila["Huella del XLSX"] != huellas_xlsx[ref[0]]:
                raise ValueError("Cambió una planilla de origen. Genere una revisión actualizada.")
            codigo = revision_fila[CODIGO].strip()
            if fila[ESTADO].casefold() != "pendiente" or not codigo or (
                fila[CODIGO].strip() and fila[CODIGO] != codigo
            ):
                raise ValueError("Solo se admiten aprobaciones pendientes con código y sin reemplazar asignaciones.")
            fila[CODIGO], fila[ESTADO] = codigo, "Verificada"
            aprobadas_ref.add(ref)
            aprobadas[fila[GESTION]] += 1
        for fila in filas:
            fila[ARCHIVO] = str(referencia(tabla, fila)[0])
        copias[tabla] = filas

    temporales = []
    try:
        for tabla, filas in copias.items():
            temporal = destino / f"lote_{uuid4().hex}.csv"
            temporales.append(temporal)
            escribir_csv(temporal, COLUMNAS, filas)
        grupos, _ = clasificar_correspondencias(temporales)
        for gestion, cantidad in aprobadas.items():
            verificadas = sum(
                fila[ESTADO].casefold() in ESTADOS_VERIFICADOS
                for filas in copias.values() for fila in filas if fila[GESTION] == gestion
            )
            listas = sum(c["listas"] for grupo, c in grupos.items() if grupo[0] == gestion)
            if cantidad and verificadas != listas:
                raise ValueError("El lote aprobado contiene conflictos, referencias incorrectas o datos inválidos.")
        for tabla, filas in copias.items():
            escribir_csv(salidas[tabla], COLUMNAS, filas)
    finally:
        for temporal in temporales:
            temporal.unlink(missing_ok=True)
    print(f"copias={len(copias)} aprobaciones_aplicadas={sum(aprobadas.values())}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True)
    propuesta = sub.add_parser("proponer")
    propuesta.add_argument("--tablas", nargs="+", type=Path, required=True)
    propuesta.add_argument("--libros", nargs="+", type=Path, required=True)
    propuesta.add_argument("--reservas", type=Path, required=True)
    propuesta.add_argument("--salida", type=Path, required=True)
    propuesta.set_defaults(ejecutar=proponer)
    aplicacion = sub.add_parser("aplicar")
    aplicacion.add_argument("revision", type=Path)
    aplicacion.add_argument("--destino", type=Path, required=True)
    aplicacion.add_argument("--sufijo", choices=("revision", "aprobado"), default="aprobado")
    aplicacion.set_defaults(ejecutar=aplicar)
    args = parser.parse_args()
    try:
        args.ejecutar(args)
    except (OSError, ValueError, csv.Error) as error:
        parser.exit(2, f"Error: {error}\n")


if __name__ == "__main__":
    main()
