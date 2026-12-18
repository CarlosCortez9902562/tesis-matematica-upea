"""Tablero de seguimiento para el entorno de demostración."""

import time
import uuid

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import path, reverse
from django.views.decorators.http import require_GET, require_http_methods

from scripts.modelo_anual_demo import RUTA_MODELO, cargar_modelo, predecir_demo

from .demo_matematica import (
    confirmar_demo, crear_excel_demo, previsualizar_demo, resumir_diagnostico,
)
from .models import Curso, GestionAcademica, Inscripcion


class SeleccionCursoForm(forms.Form):
    gestion = forms.ModelChoiceField(label="Gestión", queryset=GestionAcademica.objects.none())
    curso = forms.ModelChoiceField(label="Curso y paralelo", queryset=Curso.objects.none())

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["gestion"].queryset = GestionAcademica.objects.filter(
            inscripciones__estudiante__codigo__startswith="DEMO-",
        ).distinct()
        self.fields["curso"].queryset = Curso.objects.filter(
            inscripciones__estudiante__codigo__startswith="DEMO-",
        ).distinct()


class CargaDemoForm(SeleccionCursoForm):
    archivo = forms.FileField(
        label="Planilla XLSX de demostración",
        widget=forms.ClearableFileInput(attrs={"accept": ".xlsx"}),
    )

    def clean_gestion(self):
        gestion = self.cleaned_data["gestion"]
        if gestion.estado != GestionAcademica.Estado.ABIERTA:
            raise forms.ValidationError("Selecciona una gestión abierta para cargar las notas.")
        return gestion


def comprobar_acceso(request, escritura=False):
    if not getattr(settings, "MODO_DEMOSTRACION", False):
        raise Http404
    permisos = ["academico.view_inscripcion", "academico.view_registrodemomatematica"]
    if escritura:
        permisos += ["academico.add_registrodemomatematica", "academico.change_registrodemomatematica"]
    if not request.user.has_perms(permisos):
        raise PermissionDenied


def modelo_demo():
    return cargar_modelo(getattr(settings, "MODELO_ANUAL_DEMO_RUTA", RUTA_MODELO))


def fila_seguimiento(inscripcion, modelo):
    registro = getattr(inscripcion, "registro_demo", None)
    t1 = registro.t1 if registro else None
    resultado = predecir_demo(modelo, float(t1)) if modelo is not None and t1 is not None else None
    estado = "pendiente"
    etiqueta = "Sin T1"
    if t1 is not None and modelo is None:
        etiqueta = "Modelo pendiente"
    if resultado is not None:
        estado = "alerta" if resultado["alcanza_corte"] else "sin_alerta"
        etiqueta = "Con alerta" if resultado["alcanza_corte"] else "Bajo el corte de alerta"
    diagnostico = resumir_diagnostico(registro)
    return {
        "inscripcion": inscripcion, "registro": registro,
        "estado": estado, "etiqueta": etiqueta,
        "riesgo": resultado["probabilidad"] * 100 if resultado else None,
        "diagnostico": diagnostico,
        "refuerzos": [item for item in diagnostico if item["reforzar"]],
        "respuestas_registradas": sum(item["evaluados"] for item in diagnostico),
    }


def seleccion_inicial():
    inscripcion = Inscripcion.objects.filter(
        estudiante__codigo__startswith="DEMO-",
    ).order_by("-gestion__anio", "curso__grado", "curso__paralelo").first()
    if inscripcion:
        return {"gestion": inscripcion.gestion_id, "curso": inscripcion.curso_id}
    return None


@staff_member_required
@require_GET
def tablero(request):
    comprobar_acceso(request)
    seleccion = request.GET if request.GET else seleccion_inicial()
    form = SeleccionCursoForm(seleccion)
    filas = []
    modelo = modelo_demo()
    if seleccion is not None and form.is_valid():
        inscripciones = Inscripcion.objects.filter(
            gestion=form.cleaned_data["gestion"], curso=form.cleaned_data["curso"],
            estudiante__codigo__startswith="DEMO-", estudiante__activo=True,
        ).select_related("estudiante", "gestion", "curso", "registro_demo")
        filas = [fila_seguimiento(inscripcion, modelo) for inscripcion in inscripciones]
    conteos = {"todos": len(filas), "alerta": 0, "sin_alerta": 0, "pendiente": 0}
    for fila in filas:
        conteos[fila["estado"]] += 1
    estado = request.GET.get("estado", "todos")
    if estado not in conteos:
        estado = "todos"
    busqueda = request.GET.get("q", "").strip().upper()
    visibles = [
        fila for fila in filas
        if (estado == "todos" or fila["estado"] == estado)
        and busqueda in fila["inscripcion"].estudiante.codigo
    ]
    return render(request, "academico/seguimiento/tablero.html", {
        "form": form, "filas": visibles, "conteos": conteos, "estado": estado,
        "busqueda": busqueda, "seleccion": form.cleaned_data if form.is_bound and form.is_valid() else {},
        "corte": modelo["corte_alerta"] * 100 if modelo else None,
        "modelo_disponible": modelo is not None, "pagina": "tablero",
    })


@staff_member_required
@require_GET
def ficha(request, inscripcion_id):
    comprobar_acceso(request)
    inscripcion = get_object_or_404(
        Inscripcion.objects.select_related("estudiante", "gestion", "curso", "registro_demo"),
        pk=inscripcion_id, estudiante__codigo__startswith="DEMO-",
    )
    modelo = modelo_demo()
    fila = fila_seguimiento(inscripcion, modelo)
    fila["cierre"] = [
        (etiqueta, getattr(fila["registro"], campo) if fila["registro"] else None)
        for etiqueta, campo in (("T1", "t1"), ("T2", "t2"), ("T3", "t3"), ("Anual", "anual"))
    ]
    return render(request, "academico/seguimiento/ficha.html", {
        **fila, "corte": modelo["corte_alerta"] * 100 if modelo else None,
        "pagina": "tablero",
    })


@staff_member_required
@require_http_methods(["GET", "POST"])
def cargar(request):
    comprobar_acceso(request, escritura=True)
    form = CargaDemoForm(initial=seleccion_inicial())
    previa = None
    token = ""
    if request.method == "POST" and request.POST.get("accion") == "confirmar":
        token = request.POST.get("token", "")
        pendientes = request.session.get("cargas_demo", {})
        previa = pendientes.get(token)
        if previa is None or time.time() - previa["creada"] > 1800:
            messages.error(request, "La vista previa venció. Vuelve a cargar el archivo.")
            return redirect("seguimiento:cargar")
        try:
            creados, actualizados, iguales = confirmar_demo(previa)
        except ValidationError as error:
            messages.error(request, " ".join(error.messages))
        else:
            pendientes.pop(token, None)
            request.session["cargas_demo"] = pendientes
            messages.success(request, f"Carga confirmada. Nuevos: {creados}. Actualizados: {actualizados}. Sin cambios: {iguales}.")
            return redirect(
                f'{reverse("seguimiento:tablero")}?gestion={previa["gestion_id"]}&curso={previa["curso_id"]}'
            )
    elif request.method == "POST":
        form = CargaDemoForm(request.POST, request.FILES)
        if form.is_valid():
            try:
                previa = previsualizar_demo(
                    form.cleaned_data["archivo"], form.cleaned_data["gestion"], form.cleaned_data["curso"],
                )
            except ValidationError as error:
                form.add_error("archivo", error)
            else:
                previa["creada"] = time.time()
                pendientes = {
                    clave: valor for clave, valor in request.session.get("cargas_demo", {}).items()
                    if time.time() - valor["creada"] <= 1800
                }
                # Mantiene hasta cinco previsualizaciones independientes para varias pestañas.
                while len(pendientes) >= 5:
                    pendientes.pop(next(iter(pendientes)))
                token = uuid.uuid4().hex
                pendientes[token] = previa
                request.session["cargas_demo"] = pendientes
    return render(request, "academico/seguimiento/cargar.html", {
        "form": form, "previa": previa, "token": token, "pagina": "cargar",
    })


@staff_member_required
@require_GET
def ejemplo(request):
    comprobar_acceso(request)
    respuesta = HttpResponse(
        crear_excel_demo(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    respuesta["Content-Disposition"] = 'attachment; filename="4A_2026_FICTICIO.xlsx"'
    return respuesta


app_name = "seguimiento"
urlpatterns = [
    path("", tablero, name="tablero"),
    path("cargar/", cargar, name="cargar"),
    path("ejemplo.xlsx", ejemplo, name="ejemplo"),
    path("estudiante/<int:inscripcion_id>/", ficha, name="ficha"),
]
