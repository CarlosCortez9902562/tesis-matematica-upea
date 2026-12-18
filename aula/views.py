from functools import wraps

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache

from academico.models import GestionAcademica
from cuentas.acceso import cursos_para, perfil
from cuentas.services import clave_temporal, crear_curso, crear_persona
from historial.models import AsignacionDocente, RegistroAnual

from . import excel, forms
from .models import Actividad, Evidencia, Lote, Version
from .ordinal import NIVELES, NOMBRES, clase
from .servicios import activar, cambiar, vigente


def rol(nombre):
    def wrap(fn):
        @wraps(fn)
        @login_required
        @never_cache
        def protegida(request, *a, **k):
            if perfil(request.user) != nombre:
                raise PermissionDenied
            return fn(request, *a, **k)

        return protegida

    return wrap


def campo(req, k, n=250):
    texto = req.POST.get(k, "").strip()
    if not texto or len(texto) > n:
        raise ValueError("Revisa los campos obligatorios y su longitud.")
    return texto


def vista(req, pagina, **datos):
    return render(req, "aula/" + pagina + ".html", datos)


@login_required
@never_cache
def inicio(req):
    if perfil(req.user) == "ADMIN":
        return redirect("gestion")
    if perfil(req.user) == "ESTUDIANTE":
        return redirect("micurso")
    if perfil(req.user) != "DOCENTE":
        raise PermissionDenied
    return vista(req, "inicio", cursos=mis_cursos(req.user))


def mis_cursos(usuario):
    return forms.ofertas().filter(pk__in=cursos_para(usuario).values("pk"))


@rol("ADMIN")
@transaction.atomic
def gestion(req):
    acciones = {
        "unidad": ("Nueva unidad", forms.Unidad),
        "gestion": ("Gestión escolar", forms.Gestion),
        "curso": ("Nuevo curso", forms.Curso),
        "persona": ("Cuenta e inscripción", forms.Persona),
        "asignar": ("Permisos por curso", forms.Asignar),
    }
    k = req.GET.get("form", "")
    entrega = None
    form = None
    if k in acciones:
        form = acciones[k][1](req.POST if req.method == "POST" else None)
    if req.method == "POST":
        try:
            with transaction.atomic():
                if form is not None:
                    if not form.is_valid():
                        raise ValueError("Revisa el formulario.")
                    d = form.cleaned_data
                    if k == "unidad":
                        form.save()
                    if k == "gestion":
                        GestionAcademica.objects.update_or_create(
                            anio=d["anio"], defaults={"estado": d["estado"]}
                        )
                    if k == "curso":
                        crear_curso(
                            req.user,
                            d["unidad"],
                            d["gestion"],
                            d["grado"],
                            d["paralelo"],
                        )
                    if k == "persona":
                        if (
                            d["nombres"]
                            and get_user_model()
                            .objects.filter(
                                unidad=d["curso"].unidad, codigo__iexact=d["codigo"]
                            )
                            .exclude(first_name=d["nombres"])
                            .exists()
                        ):
                            raise ValueError(
                                "Usa la rectificación en Cuentas individuales para modificar el nombre."
                            )
                        _, entrega = crear_persona(req.user, d["curso"].unidad, **d)
                    if k == "asignar":
                        AsignacionDocente.objects.update_or_create(
                            docente=d["docente"],
                            curso=d["curso"],
                            defaults={"activa": bool(d["activa"])},
                        )
                elif "version" in req.POST:
                    activar(
                        get_object_or_404(Version, pk=req.POST["version"]),
                        req.user,
                        req.POST.get("habilitar") == "si",
                    )
                elif "cuenta" in req.POST:
                    u = get_object_or_404(
                        get_user_model().objects.select_for_update(),
                        pk=req.POST["cuenta"],
                        is_superuser=False,
                        perfil__in=["ESTUDIANTE", "DOCENTE"],
                    )
                    if "nombre" in req.POST:
                        from .models import Rectificacion

                        nombre = campo(req, "nombre", 150)
                        Rectificacion.objects.create(
                            usuario=u,
                            autor=req.user,
                            antes=u.first_name,
                            despues=nombre,
                            motivo=campo(req, "motivo"),
                        )
                        u.first_name = nombre
                    elif "reset" in req.POST:
                        clave = clave_temporal()
                        u.set_password(clave)
                        u.cambiar_clave = True
                        entrega = {"usuario": u.username, "clave": clave}
                    else:
                        u.is_active = not u.is_active
                    u.save()
                elif "retirar" in req.POST:
                    r = get_object_or_404(
                        RegistroAnual,
                        pk=req.POST["retirar"],
                        curso_unidad__in=forms.ofertas(),
                    )
                    if r.curso_unidad.gestion.estado != "ABIERTA":
                        raise ValueError("Gestión cerrada.")
                    r.situacion = (
                        "CONTINUA" if r.situacion == "RETIRADO" else "RETIRADO"
                    )
                    r.save()
                else:
                    raise PermissionDenied
                messages.success(req, "Cambios guardados.")
                if not entrega:
                    return redirect("gestion")
        except (ValidationError, ValueError, IntegrityError) as e:
            messages.error(
                req,
                "Comprueba los códigos únicos y el curso."
                if isinstance(e, IntegrityError)
                else str(e),
            )
    return vista(
        req,
        "gestion",
        acciones=acciones,
        form=form,
        titulo=acciones[k][0] if form else "",
        entrega=entrega,
        cuentas=get_user_model()
        .objects.filter(perfil__in=["DOCENTE", "ESTUDIANTE"])
        .select_related("unidad")
        .order_by("username"),
        cursos=forms.ofertas().prefetch_related(
            "asignaciones__docente", "inscripciones"
        ),
        asignaciones=AsignacionDocente.objects.filter(activa=True),
        gestiones=GestionAcademica.objects.all(),
        inscripciones=RegistroAnual.objects.filter(
            curso_unidad__in=forms.ofertas()
        ).select_related(
            "alumno",
            "curso_unidad__curso",
            "curso_unidad__gestion",
            "curso_unidad__unidad",
        ),
        versiones=Version.objects.all(),
        lotes=Lote.objects.order_by("-pk")[:35],
    )


def resumen(r):
    tareas = list(r.tareas.order_by("-pk"))
    r.estado = next(
        (
            s
            for s in ("Por devolver", "Por resolver", "Cerrado")
            if any(t.estado == s for t in tareas)
        ),
        "Sin actividad",
    )
    r.estados = [
        (s, sum(t.estado == s for t in tareas))
        for s in ("Por resolver", "Por devolver", "Cerrado")
        if any(t.estado == s for t in tareas)
    ]
    r.real = NIVELES[clase(r.t2)] if r.t2 is not None else ""
    r.pred = None
    r.distribucion = []
    if r.t1 is None:
        r.aviso = "Falta registrar T1"
    elif r.real:
        r.aviso = "T2 observado · " + r.real
    else:
        r.aviso = "Sin modelo habilitado para esta gestión"
    if r.t1 is not None:
        v = vigente(r)
        if v:
            r.pred = r.estimaciones.filter(version=v, t1=r.t1).first()
            if r.pred:
                r.distribucion = [
                    (k, n, round(p * 100, 2), str(round(p * 100, 2)))
                    for k, n, p in zip(NIVELES, NOMBRES, r.pred.probabilidades)
                ]
                r.confianza = round(r.pred.probabilidades[NIVELES.index(r.pred.nivel)] * 100, 1)
                r.incertidumbre = round(100 - r.confianza, 1)
    from .horizontes import presentar

    return presentar(r, vigente(r))


@login_required
@never_cache
def curso(req, pk):
    if perfil(req.user) not in ("ADMIN", "DOCENTE"):
        raise PermissionDenied
    c = get_object_or_404(mis_cursos(req.user), pk=pk)
    if req.GET.get("xlsx"):
        return HttpResponse(
            excel.plantilla(c),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": f'attachment; filename="Logro_{c.curso.grado}{c.curso.paralelo}_{c.gestion.anio}.xlsx"'
            },
        )
    lote = None
    if req.method == "POST":
        try:
            if req.FILES.get("libro"):
                lote = excel.revisar(c, req.user, req.FILES["libro"])
            else:
                excel.confirmar(
                    c,
                    req.user,
                    int(req.POST.get("lote", "0")),
                    req.POST.get("motivo", "")[:250],
                )
                messages.success(
                    req, "Notas confirmadas. Se conservó el historial de cambios."
                )
                return redirect("curso", pk)
        except (ValueError, IntegrityError) as e:
            messages.error(
                req, str(e) if isinstance(e, ValueError) else "Documento ya confirmado."
            )
    filas = [resumen(r) for r in excel.matricula(c).select_related("alumno__colegio")]
    totales = [
        (s, sum(r.estado == s or any(a == s for a, n in r.estados) for r in filas))
        for s in ("Sin actividad", "Por resolver", "Por devolver", "Cerrado")
    ]
    if req.GET.get("estado"):
        filas = [
            r
            for r in filas
            if r.estado == req.GET["estado"]
            or any(a == req.GET["estado"] for a, n in r.estados)
        ]
    return vista(req, "curso", c=c, filas=filas, totales=totales, lote=lote)


@rol("DOCENTE")
@transaction.atomic
def ficha(req, pk):
    r = get_object_or_404(
        RegistroAnual.objects.select_for_update()
        .filter(curso_unidad__in=mis_cursos(req.user))
        .exclude(situacion="RETIRADO"),
        pk=pk,
    )
    c = r.curso_unidad
    if not excel.matricula(c).filter(pk=pk).exists():
        raise PermissionDenied
    temas = forms.temas(r.grado)
    form = forms.Nota(initial={"t1": r.t1, "t2": r.t2, "t3": r.t3, "anual": r.anual})
    if req.method == "POST":
        try:
            if c.gestion.estado != "ABIERTA":
                raise ValueError("Gestión cerrada.")
            op = req.POST.get("op")
            if op == "nota":
                form = forms.Nota(req.POST)
                if not form.is_valid():
                    raise ValueError("Revisa las notas.")
                cambiar(r, autor=req.user, **form.cleaned_data)
            elif op in ("puntaje", "calcular", "confirmar", "corregir"):
                from .unidades import operar

                operar(req, r, op)
            elif op == "evidencia":
                tema = campo(req, "tema", 90)
                if tema not in temas:
                    raise PermissionDenied
                Evidencia.objects.create(
                    registro=r,
                    docente=req.user,
                    tema=tema,
                    detalle=campo(req, "detalle", 1200),
                )
            elif op == "tarea":
                e = (
                    get_object_or_404(r.evidencias, pk=int(req.POST["evidencia"]))
                    if req.POST.get("evidencia")
                    else None
                )
                tema = e.tema if e else campo(req, "tema", 90)
                if tema not in temas:
                    raise PermissionDenied
                Actividad.objects.create(
                    registro=r,
                    docente=req.user,
                    evidencia=e,
                    tema=tema,
                    decision=campo(req, "decision", 200),
                    ejercicio=campo(req, "ejercicio", 2000),
                )
            elif op == "revisar":
                t = get_object_or_404(
                    r.tareas.select_for_update(),
                    pk=int(req.POST.get("tarea", 0)),
                    enviada__isnull=False,
                    revisada__isnull=True,
                )
                t.devolucion = campo(req, "devolucion", 1600)
                t.revisada = timezone.now()
                t.revisor = req.user
                t.save()
            else:
                raise PermissionDenied
            messages.success(req, "Registro guardado.")
            return redirect("ficha", pk)
        except ValueError as e:
            messages.error(req, str(e))
    from .unidades import por_tema

    return vista(
        req,
        "ficha",
        **por_tema(r),
        c=c,
        r=resumen(r),
        form=form,
        temas=temas,
        tareas=r.tareas.order_by("-pk"),
    )


def propias(u):
    if not u.alumno_id or u.alumno.colegio_id != u.unidad_id:
        raise PermissionDenied
    return Actividad.objects.filter(
        registro__alumno=u.alumno,
        registro__curso_unidad__in=forms.ofertas().filter(unidad=u.unidad),
    ).exclude(registro__situacion="RETIRADO")


@rol("ESTUDIANTE")
@transaction.atomic
def practica(req, pk=None):
    qs = propias(req.user)
    t = get_object_or_404(qs.select_for_update(), pk=pk) if pk else None
    if req.method == "POST":
        if not t or t.enviada or t.registro.curso_unidad.gestion.estado != "ABIERTA":
            raise PermissionDenied
        try:
            t.respuesta = campo(req, "respuesta", 2500)
            t.enviada = timezone.now()
            t.save()
            messages.success(req, "Tu docente ya puede revisar la entrega.")
            return redirect("practica")
        except ValueError as e:
            messages.error(req, str(e))
    return vista(
        req,
        "practica",
        t=t,
        tareas=qs.order_by("-fecha"),
        total=qs.count(),
        listas=qs.filter(enviada__isnull=False).count(),
    )
