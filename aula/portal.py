from collections import defaultdict, Counter
from io import BytesIO
from statistics import mean
from PIL import Image, ImageOps
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, Http404
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.cache import never_cache
from django import forms
from django.db.models import F
from cuentas.acceso import exigir
from historial.models import RegistroAnual
from .views import vista, rol, mis_cursos, resumen, propias
from .models import PerfilAlumno, Avance, Puntaje
from .forms import ofertas
from . import unidades
from .ordinal import clase, NIVELES
from .horizontes import presentar
from .servicios import vigente


@rol("ESTUDIANTE")
def propio(req, progreso=False):
    propias(req.user)
    registros = (
        req.user.alumno.registros.filter(
            curso_unidad__in=ofertas().filter(unidad=req.user.unidad)
        )
        .exclude(situacion="RETIRADO")
        .order_by("-gestion")
    )
    r = (
        get_object_or_404(registros, pk=req.GET["registro"])
        if req.GET.get("registro", "").isdigit()
        else registros.first()
    )
    if not r:
        return vista(req, "micurso", r=None)
    c = r.curso_unidad
    return vista(
        req,
        "micurso",
        progreso=progreso,
        r=resumen(r),
        registros=registros,
        c=c,
        puntos=unidades.lista(r),
        temario=temario(c),
        tareas=r.tareas.order_by("-pk"),
        siguiente=r.tareas.filter(enviada__isnull=True).order_by("pk").first(),
    )


@rol("ESTUDIANTE")
def avatar(req):
    propias(req.user)
    p = get_object_or_404(PerfilAlumno, usuario=req.user)
    if not p.foto:
        raise Http404
    return HttpResponse(
        bytes(p.foto),
        content_type="image/jpeg",
        headers={"Cache-Control": "private, no-store"},
    )


class Perfil(forms.Form):
    apodo = forms.CharField(max_length=40, required=False)
    foto = forms.FileField(label="Foto · JPG, PNG o WebP de hasta 2 MB", required=False)
    quitar = forms.BooleanField(label="Volver a mis iniciales", required=False)

    def clean_foto(self):
        f = self.cleaned_data["foto"]
        if not f:
            return
        try:
            if f.size > 2097152:
                raise ValueError
            with Image.open(f, formats=["PNG", "JPEG", "WEBP"]) as im:
                if im.width * im.height > 12000000 or getattr(im, "is_animated", False):
                    raise ValueError
                img = ImageOps.fit(
                    ImageOps.exif_transpose(im).convert("RGB"), (320, 320)
                )
                buf = BytesIO()
                img.info.clear()
                img.save(buf, "JPEG", quality=85)
                return buf.getvalue()
        except (ValueError, Image.DecompressionBombError, OSError, SyntaxError) as e:
            raise forms.ValidationError(
                "Elige una foto válida de hasta 2 MB y 12 megapíxeles."
            ) from e


@rol("ESTUDIANTE")
def editar(req):
    propias(req.user)
    p, _ = PerfilAlumno.objects.get_or_create(usuario=req.user)
    f = Perfil(
        req.POST if req.method == "POST" else None,
        req.FILES,
        initial={"apodo": p.apodo},
    )
    if req.method == "POST" and f.is_valid():
        p.apodo = f.cleaned_data["apodo"]
        p.foto = None if f.cleaned_data["quitar"] else f.cleaned_data["foto"] or p.foto
        p.save()
        messages.success(req, "Perfil actualizado.")
        return redirect("perfil")
    letras = "".join(
        x[0] for x in (req.user.first_name or req.user.username).split()[:2]
    ).upper()
    return vista(req, "perfil", p=p, form=f, letras=letras)


def temario(c):
    fechas = {a.tema: a.fecha for a in c.avances.all()}
    return [(t, n, fechas.get(t)) for t, n in unidades.catalogo(c.curso.grado).items()]


@rol("DOCENTE")
def temas(req, pk):
    c = get_object_or_404(mis_cursos(req.user), pk=pk)
    opciones = unidades.catalogo(c.curso.grado)
    lote = None
    if req.GET.get("excel"):
        return HttpResponse(
            unidades.formato(c),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": f'attachment; filename="Temas_{c.curso.grado}{c.curso.paralelo}_{c.gestion.anio}.xlsx"'
            },
        )
    if req.method == "POST":
        try:
            if c.gestion.estado != "ABIERTA":
                raise ValueError("Gestión cerrada.")
            if req.FILES.get("libro"):
                lote = unidades.revisar(c, req.user, req.FILES["libro"])
            elif "lote" in req.POST:
                unidades.confirmar(c, req.user, req.POST["lote"])
            else:
                from datetime import date

                fecha = date.fromisoformat(req.POST.get("fecha", ""))
                tema = req.POST.get("tema")
                if fecha.year != c.gestion.anio or tema not in opciones:
                    raise ValueError
                Avance.objects.update_or_create(
                    curso=c, tema=tema, defaults={"docente": req.user, "fecha": fecha}
                )
            if not lote:
                messages.success(req, "Registro guardado.")
                return redirect("temario", pk)
        except ValueError as e:
            messages.error(req, str(e) or "Comprueba el tema y el año de la fecha.")
    return vista(req, "temario", c=c, temario=temario(c), lote=lote)


PERIODOS = {"t1": "T1", "t2": "T2", "t3": "T3", "anual": "Anual"}


def resumen_notas(filas, k):
    valores = [getattr(r, k) for r in filas if getattr(r, k) is not None]
    return (
        round(float(mean(valores)), 1) if valores else None,
        len(valores),
        len(filas) - len(valores),
    )


@login_required
@never_cache
def analitica(req, pred=False):
    exigir(req, ["DOCENTE", "ADMIN"])
    cursos = list(
        mis_cursos(req.user).order_by(
            "-gestion__anio", "curso__grado", "curso__paralelo"
        )
    )
    opciones = {
        "unidad": ("Unidad", sorted({c.unidad.codigo for c in cursos})),
        "gestion": (
            "Gestión",
            sorted({str(c.gestion.anio) for c in cursos}, reverse=True),
        ),
        "grado": ("Grado", ["4", "5"]),
        "paralelo": ("Paralelo", ["A", "B"]),
    }
    periodo = req.GET.get("periodo", "t1")
    if periodo not in PERIODOS:
        periodo = "t1"
    seleccion = [
        c
        for c in cursos
        if all(
            not req.GET.get(k) or req.GET[k] == str(v)
            for k, v in zip(
                opciones,
                [c.unidad.codigo, c.gestion.anio, c.curso.grado, c.curso.paralelo],
            )
        )
    ]
    temas = sorted({t for c in seleccion for t in unidades.catalogo(c.curso.grado)})
    if not pred:
        opciones["tema"] = ("Tema", temas)
    filtros = [(k, n, v, req.GET.get(k)) for k, (n, v) in opciones.items()]
    filas = (
        RegistroAnual.objects.filter(
            curso_unidad__in=seleccion,
            alumno__colegio=F("curso_unidad__unidad"),
            gestion=F("curso_unidad__gestion__anio"),
            grado=F("curso_unidad__curso__grado"),
            paralelo=F("curso_unidad__curso__paralelo"),
        )
        .exclude(situacion="RETIRADO")
        .select_related("alumno__colegio", "curso_unidad__unidad")
        .order_by("-gestion", "grado", "paralelo", "alumno__codigo")
    )
    codigo = req.GET.get("codigo", "").strip()
    if codigo:
        filas = filas.filter(alumno__codigo__iexact=codigo)
    contexto = dict(
        filtros=filtros,
        codigo=codigo,
        periodos=PERIODOS,
        periodo=periodo,
        actual=PERIODOS[periodo],
        demo=any(c.unidad.es_demostracion for c in seleccion),
    )
    if pred:
        detalle = req.GET.get("registro", "")
        if detalle.isdigit():
            return vista(
                req,
                "analitica",
                pred=True,
                r=resumen(get_object_or_404(filas, pk=detalle)),
                **contexto,
            )
        for r in filas:
            presentar(r, vigente(r))
        return vista(req, "analitica", pred=True, filas=filas, **contexto)
    tema = req.GET.get("tema", "")
    pts = Puntaje.objects.filter(evidencia__registro__in=filas).select_related(
        "evidencia"
    )
    if periodo != "anual":
        pts = pts.filter(trimestre=int(periodo[1]))
    if tema:
        pts = pts.filter(evidencia__tema=tema)
        ids = set(pts.values_list("evidencia__registro_id", flat=True))
        filas = [r for r in filas if r.pk in ids]
    filas = list(filas)
    grupos = defaultdict(list)
    for r in filas:
        grupos[
            f"{r.curso_unidad.unidad.codigo} · {r.gestion} · {r.grado}° {r.paralelo}"
        ].append(r)
    cursos_media = [(k, *resumen_notas(v, periodo)) for k, v in grupos.items()]
    serie = [(v, *resumen_notas(filas, k)) for k, v in PERIODOS.items()]
    puntos = [
        (35 + i * 106, round(125 - m, 1) if m is not None else None, n, m)
        for i, (n, m, _, _) in enumerate(serie)
    ]
    tramos = [(a, b) for a, b in zip(puntos, puntos[1:]) if None not in [a[1], b[1]]]
    conteo = Counter(
        clase(getattr(r, periodo)) for r in filas if getattr(r, periodo) is not None
    )
    total = sum(conteo.values())
    ang = 0
    niveles = []
    colores = []
    for i, color in enumerate(["#bf502e", "#ebae34", "#008575", "#5049b8"]):
        previo = ang
        ang += 360 * conteo[i] / (total or 1)
        colores.append(f"{color} {previo}deg {ang}deg")
        niveles.append((NIVELES[i], conteo[i], color))
    rend = defaultdict(lambda: defaultdict(list))
    for p in pts:
        rend[p.evidencia.tema][p.evidencia.registro_id].append(float(p.porcentaje))
    areas = sorted(
        [
            (
                t,
                round(mean(mean(v) for v in grupo.values()), 1),
                len(grupo),
                sum(map(len, grupo.values())),
            )
            for t, grupo in rend.items()
        ],
        key=lambda z: z[1],
    )
    return vista(
        req,
        "analitica",
        filas=filas,
        serie=serie,
        puntos=puntos,
        tramos=tramos,
        grupos=cursos_media,
        niveles=niveles,
        anillo=",".join(colores) if total else "#e5e7ee",
        total=total,
        areas=areas,
        **contexto,
    )
