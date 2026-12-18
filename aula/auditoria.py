"""Exploración local sin guardar ni publicar nombres. Ejecutar como módulo."""

import hashlib
import json
import os
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from openpyxl import load_workbook

from .analisis import entrenar
from .ordinal import NIVELES, clase


def clave(n):
    return " ".join(unicodedata.normalize("NFC", str(n)).upper().split())


def auditar(origen, catalogos=None):
    from academico.importacion_matematica import _procesar_xlsx

    alias = defaultdict(set)
    if catalogos:
        for p in Path(catalogos).glob("Catalogo*.xlsx"):
            w = load_workbook(p, read_only=True, data_only=True)
            for cod, n, *_ in w.active.iter_rows(min_row=2, values_only=True):
                if cod and n:
                    alias[clave(n)].add(str(cod))
            w.close()
    incidencias = []
    filas = []
    vistos = set()
    grupos = set()
    out = {}
    for p in sorted(Path(origen).glob("*.xlsx")):
        sha = hashlib.sha256(p.read_bytes()).digest()
        if sha in vistos:
            continue
        vistos.add(sha)
        datos = []

        def recoger(meta, rows, periodos, r):
            if meta["grado"] in (4, 5) and meta["paralelo"] in ("A", "B"):
                datos.extend((meta, *z) for z in rows)

        with p.open("rb") as f:
            r = _procesar_xlsx(f, {}, recoger, pares_cz=True)
        if any("Falta la columna" not in i[2] for i in r["incidencias"]):
            raise ValueError(f"Revisar libro {p.name}: {r['incidencias'][:2]}")
        if not datos:
            continue
        w = load_workbook(p, read_only=True, data_only=True)
        hojas = {}
        for meta, h, i, cod, notas in datos:
            y = meta["gestion"]
            key = f"{y}-{meta['grado']}{meta['paralelo']}"
            if key not in hojas:
                if key in grupos:
                    raise ValueError("Dos documentos distintos para " + key)
                grupos.add(key)
                hojas[key] = list(w[h].values)
                out[key] = Counter()
            a = hojas[key][i - 1]
            ident = clave(a[1])
            if len(alias[ident]) > 1:
                raise ValueError("Correspondencia ambigua")
            codigo = cod or next(iter(alias[ident]), "")
            k = codigo or "TEMP-" + hashlib.sha256(ident.encode()).hexdigest()
            q = out[key]
            q["filas"] += 1
            q["con_codigo"] += bool(codigo)
            n1, n2 = notas[0][1], notas[1][1]
            if not all(type(n) in (float, int) and 0 <= n <= 100 for n in [n1, n2]):
                incidencias.append([key, i, "Par incompleto o inválido"])
                q["incompletas"] += 1
                continue
            q["pares"] += 1
            b = h == "BOLETIN"
            ok = True
            for j in [11, 15 if b else 14]:
                if (
                    not all(type(t) in (int, float) for t in a[j - 2 : j])
                    or abs(sum(a[j - 2 : j]) - a[j]) > 0.001
                ):
                    incidencias.append(
                        [key, i, "Revisar suma T1" if j == 11 else "Revisar suma T2"]
                    )
                    ok = False
                    q["componentes_T1" if j == 11 else "componentes_T2"] += 1
                if b and a[j + 1] != NIVELES[clase(a[j])]:
                    ok = False
                    incidencias.append(
                        [key, i, "Revisar nivel T1" if j == 11 else "Revisar nivel T2"]
                    )
                    q["categoria"] += 1
            if ok:
                q["consistentes"] += 1
            filas.append((y, k, n1, n2, ok, key))
        w.close()
    cuenta = Counter((y, k) for y, k, *_ in filas)
    resultado = {
        "cursos": dict(sorted(out.items())),
        "revisar_filas": sorted(incidencias),
        "duplicadas": sum(n for n in cuenta.values() if n > 1),
    }
    for nombre, filtro in [
        ("control", lambda y, ok: ok and y != 2025),
        ("sensibilidad", lambda y, ok: True),
    ]:
        elegidas = [
            (y, k, a, b)
            for y, k, a, b, ok, _ in filas
            if filtro(y, ok) and cuenta[y, k] == 1
        ]
        try:
            resultado[nombre] = entrenar(elegidas, "EXPLORATORIO", 2026)
        except ValueError as e:
            resultado[nombre] = str(e)
    return resultado


if __name__ == "__main__":
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.aula_test")
    import django

    django.setup()
    print(json.dumps(auditar(*sys.argv[1:]), indent=2))
