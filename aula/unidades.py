"""Registro independiente de evidencias y notas oficiales."""

from decimal import Decimal
from io import BytesIO
from zipfile import ZipFile
from django import forms
from django.db import transaction
from django.shortcuts import get_object_or_404
from openpyxl import Workbook, load_workbook
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.styles import Font, PatternFill
from historial.contenidos import CONTENIDOS
from .models import Calculo, Puntaje, Evidencia, Lote
from .ordinal import huella
from .servicios import cambiar
from .excel import identidad, matricula, MAX_XLSX, MAX_DESCOMPRIMIDO


def catalogo(grado):
    return {t: n for _, n, t, *rest in CONTENIDOS[grado]}


class Unidad(forms.Form):
    tema = forms.ChoiceField()
    fecha = forms.DateField(
        widget=forms.DateInput(attrs={"type": "date"}), input_formats=["%Y-%m-%d"]
    )
    obtenido = forms.DecimalField(
        min_value=0, max_digits=7, decimal_places=2, localize=True
    )
    maximo = forms.DecimalField(
        label="Máximo",
        min_value=Decimal(".01"),
        max_digits=7,
        decimal_places=2,
        localize=True,
    )
    peso = forms.DecimalField(
        label="Peso opcional (%)",
        min_value=0,
        max_value=100,
        decimal_places=2,
        required=False,
        localize=True,
    )

    def __init__(self, r, *a, **kw):
        super().__init__(*a, **kw)
        self.r = r
        self.fields["tema"].choices = [
            (t, f"T{n} · {t}") for t, n in catalogo(r.grado).items()
        ]

    def clean(self):
        d = super().clean()
        if d.get("fecha") and d["fecha"].year != self.r.gestion:
            self.add_error("fecha", "La fecha debe corresponder a la gestión.")
        if d.get("obtenido", 0) > d.get("maximo", 0):
            self.add_error("obtenido", "Supera el máximo.")
        return d


def lista(r):
    return (
        Puntaje.objects.filter(evidencia__registro=r)
        .select_related("evidencia")
        .order_by("fecha", "pk")
    )


def guardar(r, u, d, origen="Manual"):
    if lista(r).filter(evidencia__tema=d["tema"], fecha=d["fecha"]).exists():
        raise ValueError("Ya existe un puntaje de este tema en esa fecha.")
    tema = d["tema"]
    e = Evidencia.objects.create(
        registro=r,
        docente=u,
        tema=tema,
        detalle=f"{d['fecha']} · {d['obtenido']} de {d['maximo']} puntos",
    )
    Puntaje.objects.create(
        evidencia=e,
        origen=origen,
        trimestre=catalogo(r.grado)[tema],
        **{k: d[k] for k in ["fecha", "obtenido", "maximo", "peso"]},
    )


def por_tema(r):
    return dict(
        unidad=getattr(r, "form_tema", None) or Unidad(r),
        puntos=lista(r),
        calculo=r.calculos.order_by("-pk").first(),
    )


def operar(req, r, op):
    if op == "corregir":
        from .models import AjustePuntaje

        p = get_object_or_404(lista(r), pk=req.POST.get("punto"))
        motivo = req.POST.get("motivo", "").strip()
        f = Unidad(
            r,
            dict(
                tema=p.evidencia.tema,
                fecha=p.fecha,
                **{k: req.POST.get(k) for k in ("obtenido", "maximo", "peso")},
            ),
        )
        if not f.is_valid() or not motivo or len(motivo) > 250:
            raise ValueError("Comprueba puntajes, peso y motivo de corrección.")

        def foto():
            return [str(p.obtenido), str(p.maximo), str(p.peso or 0)]

        antes = foto()
        p.obtenido, p.maximo, p.peso = [
            f.cleaned_data[k] for k in ("obtenido", "maximo", "peso")
        ]
        p.save()
        AjustePuntaje.objects.create(
            puntaje=p, autor=req.user, previo=antes, nuevo=foto(), motivo=motivo
        )
        Evidencia.objects.create(
            registro=r,
            docente=req.user,
            tema=p.evidencia.tema,
            detalle=f"Corrección de {p.fecha} · {p.obtenido} de {p.maximo} puntos. {motivo}",
        )
        return
    if op == "puntaje":
        r.form_tema = Unidad(r, req.POST)
        if not r.form_tema.is_valid():
            raise ValueError("Revisa los campos de la unidad.")
        return guardar(r, req.user, r.form_tema.cleaned_data)
    datos = list(lista(r).filter(trimestre=1, peso__gt=0))
    if sum(p.peso for p in datos) != 100:
        raise ValueError(
            "Los pesos positivos de T1 deben sumar 100 %. Los registros sin peso son diagnósticos."
        )
    valor = sum(p.obtenido / p.maximo * p.peso for p in datos).quantize(Decimal(".01"))
    ids = [[p.pk, str(p.obtenido), str(p.maximo), str(p.peso)] for p in datos]
    if op == "calcular":
        regla = req.POST.get("regla", "").strip()
        if not regla or len(regla) > 250:
            raise ValueError("Indica el respaldo de la ponderación.")
        Calculo.objects.create(
            registro=r, autor=req.user, regla=regla, valor=valor, componentes=ids
        )
    else:
        previo = get_object_or_404(
            r.calculos, autor=req.user, pk=req.POST["calculo"], confirmado=False
        )
        if (
            previo.componentes != ids
            or previo.valor != valor
            or previo != r.calculos.last()
        ):
            raise ValueError("Recalcula antes de confirmar.")
        cambiar(r, valor, None, req.user, "Ponderación · " + previo.regla[:230])
        previo.confirmado = True
        previo.save()


CAB = ["Código", "Tema", "Fecha AAAA-MM-DD", "Obtenido", "Máximo", "Peso %"]


def formato(c):
    w = Workbook()
    h = w.active
    h.title = "Unidades"
    h.append(identidad(c))
    h.append(CAB)
    for r in matricula(c).select_related("alumno"):
        h.append([r.alumno.codigo])
    s = w.create_sheet("Temas")
    for t, n in catalogo(c.curso.grado).items():
        s.append([t, "T" + str(n)])
    for hoja in (h, s):
        for col, dim in zip("ABCDEF", [45 if hoja == s else 24, 46, 25, 16, 14, 14]):
            hoja.column_dimensions[col].width = dim
    dv = DataValidation(
        type="list", formula1=f"'Temas'!$A$1:$A${s.max_row}", showErrorMessage=True
    )
    h.add_data_validation(dv)
    dv.add("B3:B2000")
    for a in h[2]:
        a.fill = PatternFill("solid", fgColor="24264A")
        a.font = Font(color="FFFFFF", bold=True)
    h.freeze_panes = "B3"
    f = BytesIO()
    w.save(f)
    return f.getvalue()


def revisar(c, u, archivo):
    if archivo.size > MAX_XLSX or not archivo.name.lower().endswith(".xlsx"):
        raise ValueError("Usa un Excel XLSX de hasta 5 MB.")
    data = archivo.read()
    try:
        with ZipFile(BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_DESCOMPRIMIDO:
                raise ValueError
        w = load_workbook(BytesIO(data), read_only=True, keep_links=False)
        h = w["Unidades"]
        if (h.max_row or 0) > 2000 or (h.max_column or 0) > 6:
            raise ValueError
        filas = list(h.iter_rows(max_col=6, max_row=2001))
        w.close()
    except Exception as e:
        raise ValueError("Libro inválido. Descarga la plantilla de unidades.") from e
    if (
        tuple(a.value for a in filas[0][:4]) != identidad(c)
        or [a.value for a in filas[1]] != CAB
    ):
        raise ValueError("Curso o columnas incorrectas.")
    alumnos = {r.alumno.codigo: r for r in matricula(c).select_related("alumno")}
    vistos = set()
    buenas = []
    errores = []
    for i, fila in enumerate(filas[2:], 3):
        cod, *campos = [a.value for a in fila]
        if all(x is None for x in campos):
            continue
        r = alumnos.get(str(cod))
        f = (
            Unidad(
                r, dict(zip(["tema", "fecha", "obtenido", "maximo", "peso"], campos))
            )
            if r
            else None
        )
        if (
            i > 2000
            or any(a.data_type == "f" for a in fila)
            or not f
            or not f.is_valid()
        ):
            errores.append(
                f"Fila {i} · Comprueba código, fecha, tema y puntajes. Pega valores sin fórmulas."
            )
            continue
        d = {k: str(v) if v is not None else "" for k, v in f.cleaned_data.items()}
        key = (r.pk, d["tema"], d["fecha"])
        if (
            key in vistos
            or lista(r).filter(evidencia__tema=key[1], fecha=key[2]).exists()
        ):
            errores.append(f"Fila {i} · Registro repetido.")
        vistos.add(key)
        buenas.append(dict(id=r.pk, codigo=cod, unidad=d))
    if not buenas:
        errores.append("Sin puntajes válidos.")
    return Lote.objects.create(
        curso=c,
        autor=u,
        huella=huella(buenas),
        filas=buenas,
        errores=errores,
        estado="Con incidencias" if errores else "En revisión",
    )


@transaction.atomic
def confirmar(c, u, pk):
    l = get_object_or_404(
        Lote.objects.select_for_update(), pk=pk, curso=c, autor=u, estado="En revisión"
    )
    if (
        c.gestion.estado != "ABIERTA"
        or l.errores
        or not all("unidad" in a for a in l.filas)
    ):
        raise ValueError("Gestión cerrada o lote inválido.")
    for a in l.filas:
        r = get_object_or_404(
            matricula(c).select_for_update(), pk=a["id"], alumno__codigo=a["codigo"]
        )
        f = Unidad(r, a["unidad"])
        if not f.is_valid():
            raise ValueError("Comprueba los puntajes.")
        guardar(r, u, f.cleaned_data, f"Excel {l.pk}")
    l.estado = "Confirmado"
    l.save()
