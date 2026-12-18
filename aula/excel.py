from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile

from django.db import transaction
from django.shortcuts import get_object_or_404
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from academico.importacion_matematica import MAX_DESCOMPRIMIDO, MAX_XLSX, _procesar_xlsx

from .models import Lote
from .cotejo import Cotejo
from .ordinal import NIVELES, clase, huella, nota
from .servicios import cambiar, par


def matricula(c):
    return c.inscripciones.filter(
        alumno__colegio=c.unidad,
        grado=c.curso.grado,
        gestion=c.gestion.anio,
        paralelo=c.curso.paralelo,
    ).exclude(situacion="RETIRADO")


def identidad(c):
    return (c.unidad.codigo, c.gestion.anio, c.curso.grado, c.curso.paralelo)


def plantilla(c):
    w = Workbook()
    h = w.active
    h.title = "Logro"
    h.append(["Unidad", "Gestión", "Grado", "Paralelo"])
    h.append(identidad(c))
    h.append(
        ["Una fila por código. T2, T3 y final son opcionales. Usa notas de 0 a 100."]
    )
    h.merge_cells("A3:D3")
    h.append(["Código interno", "T1", "T2 observado", "T3 observado", "Final oficial"])
    for r in matricula(c).select_related("alumno"):
        h.append([r.alumno.codigo, *par(r), r.t3, r.anual])
        h.cell(h.max_row, 1).data_type = "s"
    h["A2"].data_type = "s"
    h.freeze_panes = "B5"
    for col in "ABCDE":
        h.column_dimensions[col].width = 25
    for i in [1, 4]:
        for celda in h[i]:
            celda.fill = PatternFill("solid", fgColor="123451" if i == 1 else "00746A")
            celda.font = Font(color="FFFFFF", bold=True)
        h.row_dimensions[i].height = 24
    dv = DataValidation(
        type="decimal",
        operator="between",
        formula1="0",
        formula2="100",
        allow_blank=True,
        showErrorMessage=True,
    )
    h.add_data_validation(dv)
    dv.add("B5:E2000")
    f = BytesIO()
    w.save(f)
    return f.getvalue()


def leer(f, c):
    if len(f) > MAX_XLSX:
        raise ValueError("Supera 5 MB.")
    with ZipFile(BytesIO(f)) as z:
        if sum(i.file_size for i in z.infolist()) > MAX_DESCOMPRIMIDO:
            raise ValueError("Libro demasiado grande.")
    w = load_workbook(BytesIO(f), read_only=True, data_only=True, keep_links=False)
    try:
        if "Logro" in w:
            h = w["Logro"]
            h.reset_dimensions()
            it = h.iter_rows(max_row=2001, max_col=5, values_only=True)
            next(it)
            if next(it)[:4] != identidad(c) or len(w.sheetnames) != 1:
                raise ValueError("La selección no coincide con el libro.")
            next(it)
            cab = next(it)
            if cab[:3] != ("Código interno", "T1", "T2 observado") or cab[3:] not in [
                (None, None),
                ("T3 observado", "Final oficial"),
            ]:
                raise ValueError("Encabezados modificados.")
            raw = [
                (i, *a[:5])
                for i, a in enumerate(it, 5)
                if any(x is not None for x in a)
            ]
            if raw and raw[-1][0] > 2000:
                raise ValueError("Supera 2000 filas.")
            formulas = load_workbook(
                BytesIO(f), read_only=True, data_only=False, keep_links=False
            )
            try:
                s = formulas["Logro"]
                s.reset_dimensions()
                if any(
                    getattr(t, "data_type", "") == "f"
                    for row in s.iter_rows(max_row=2001, max_col=5)
                    for t in row
                ):
                    raise ValueError(
                        "Pega valores, sin fórmulas, en la plantilla Logro."
                    )
            finally:
                formulas.close()
            return raw, []
        raw = []
        errores = []

        def recoger(meta, datos, periodos, res):
            if (meta["gestion"], meta["grado"], meta["paralelo"]) != identidad(c)[1:]:
                return
            hojas = {}
            cotejos = {}
            for h, i, k, notas in datos:
                if h not in hojas:
                    hojas[h] = list(
                        w[h].iter_rows(max_col=17, max_row=2000, values_only=True)
                    )
                vals = hojas[h][i - 1]
                if notas[1][0] and notas[1][1] is None:
                    errores.append(
                        f"Fila {i}: T2 sin valor guardado. Verifica la fórmula."
                    )
                if (
                    h in ("CENTRALIZADOR", "BOLETIN")
                    and i >= (18 if h == "BOLETIN" else 16)
                    and str(hojas[h][0][0]).upper() not in ("MATEMÁTICA", "MATEMATICA")
                    and str(hojas[h][14 if h == "BOLETIN" else 12][1]).strip().upper()
                    == "APELLIDOS Y NOMBRES"
                ):
                    if h not in cotejos:
                        cotejos[h] = Cotejo(w, meta["gestion"], h)
                    for j in (11, 15 if h == "BOLETIN" else 14):
                        kperiodo = "t1" if j == 11 else "t2"
                        if type(vals[j]) in (float, int) and cotejos[h].disponible:
                            comprobada, avisos = cotejos[h].periodo(i, vals, kperiodo, j)
                            if comprobada is None:
                                errores.append(f"Fila {i}: {kperiodo} sin corroborar.")
                            elif any("ajuste adicional" in av for av in avisos):
                                errores.append(f"Fila {i}: {kperiodo} adicional corroborado; usa cotejar_archivo en base privada tras autorización.")
                            elif avisos:
                                errores.append(f"Fila {i}: {kperiodo} etiqueta discrepante; usa cotejar_archivo en base privada tras autorización.")
                            continue
                        if type(vals[j]) in (float, int) and (
                            not all(type(t) in (float, int) for t in vals[j - 2 : j])
                            or abs(sum(vals[j - 2 : j]) - vals[j]) > 0.001
                            or (
                                h == "BOLETIN"
                                and vals[j + 1] != NIVELES[clase(vals[j])]
                            )
                        ):
                            errores.append(
                                f"Fila {i}: revisa componentes y nivel de {'T1' if j == 11 else 'T2'}."
                            )
                raw.append((i, k, notas[0][1], notas[1][1]))

        r = _procesar_xlsx(BytesIO(f), {}, recoger, pares_cz=True)
        errores.extend(
            f"{h} · {n}: {e}"
            for h, n, e in r["incidencias"]
            if not str(h).startswith("CZ")
            or str(h).replace(" ", "").endswith(c.curso.paralelo)
        )
        return raw, errores
    finally:
        w.close()


def completa(r):
    return par(r) + [nota(x) if x is not None else None for x in (r.t3, r.anual)]


def revisar(c, u, archivo):
    if archivo.size > MAX_XLSX or not archivo.name.lower().endswith(".xlsx"):
        raise ValueError("Selecciona un XLSX de hasta 5 MB.")
    f = archivo.read()
    digest = sha256(f).hexdigest()
    if Lote.objects.filter(curso=c, huella=digest, estado="Confirmado").exists():
        raise ValueError("Este documento ya fue confirmado.")
    try:
        raw, errores = leer(f, c)
    except ValueError:
        raise
    except Exception as e:
        raise ValueError(
            "Libro ilegible o incompleto. Descarga la plantilla del curso."
        ) from e
    if not raw:
        errores.append("No se encontraron filas de este curso.")
    inscritos = {
        r.alumno.codigo.upper(): r for r in matricula(c).select_related("alumno")
    }
    vistos = set()
    filas = []
    for i, k, a, b, *extras in raw:
        codigo = str(k or "").strip().upper()
        try:
            if not codigo or codigo not in inscritos:
                raise ValueError("Falta el código o no está inscrito en el curso.")
            if codigo in vistos:
                raise ValueError("Código repetido.")
            vistos.add(codigo)
            r = inscritos[codigo]
            if a is None:
                raise ValueError("Falta T1. Retira la fila si aún no hay nota.")
            t3, anual = [
                nota(x) if x is not None else None for x in (extras or [None, None])
            ]
            if (t3 is not None and b is None and r.t2 is None) or (
                anual is not None and t3 is None and r.t3 is None
            ):
                raise ValueError("Faltan notas de trimestres anteriores.")
            filas.append(
                dict(
                    id=r.pk,
                    fila=i,
                    codigo=codigo,
                    antes=completa(r),
                    t3=t3,
                    anual=anual,
                    t1=nota(a),
                    t2=nota(b) if b is not None else None,
                )
            )
        except ValueError as e:
            errores.append(f"Fila {i}: {e}")
    if not errores:
        digest = huella(
            sorted((r["codigo"], r["t1"], r["t2"], r["t3"], r["anual"]) for r in filas)
        )
        if Lote.objects.filter(curso=c, huella=digest, estado="Confirmado").exists():
            raise ValueError("Este documento ya fue confirmado.")
    return Lote.objects.create(
        autor=u,
        curso=c,
        huella=digest,
        filas=filas,
        errores=errores,
        estado="Con incidencias" if errores else "En revisión",
    )


@transaction.atomic
def confirmar(c, u, pk, motivo):
    lote = get_object_or_404(Lote.objects.select_for_update(), curso=c, autor=u, pk=pk)
    if (
        any("antes" not in f for f in lote.filas)
        or lote.estado != "En revisión"
        or lote.errores
        or Lote.objects.filter(
            curso=c, huella=lote.huella, estado="Confirmado"
        ).exists()
    ):
        raise ValueError("Lote duplicado, inválido o confirmado.")
    for f in sorted(lote.filas, key=lambda z: z["id"]):
        r = matricula(c).select_for_update().filter(pk=f["id"]).first()
        if not r or r.alumno.codigo.upper() != f["codigo"] or completa(r) != f["antes"]:
            raise ValueError("Los registros cambiaron. Revisa el archivo otra vez.")
        cambiar(r, f["t1"], f["t2"], u, motivo, lote, t3=f["t3"], anual=f["anual"])
    lote.estado = "Confirmado"
    lote.save()
