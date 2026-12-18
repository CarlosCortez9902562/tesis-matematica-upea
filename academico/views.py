import csv
from base64 import b64encode
from io import StringIO
from pathlib import PurePath

from django import forms
from django.conf import settings
from django.template.response import TemplateResponse
from django.urls import reverse

from scripts.modelo_anual_demo import RUTA_MODELO, cargar_modelo, predecir_demo

from .importacion_matematica import MAX_XLSX, previsualizar_xlsx
from .models import Curso


class PrediccionAnualDemoForm(forms.Form):
    t1 = forms.FloatField(label="Nota de Matemática en T1", min_value=0, max_value=100)


def prediccion_anual_demo(request, model_admin):
    modelo = cargar_modelo(getattr(settings, "MODELO_ANUAL_DEMO_RUTA", RUTA_MODELO))
    form = PrediccionAnualDemoForm(request.POST if request.method == "POST" else None)
    prediccion = None
    if request.method == "POST" and form.is_valid() and modelo is not None:
        prediccion = predecir_demo(modelo, form.cleaned_data["t1"])
        prediccion["porcentaje"] = 100 * prediccion["probabilidad"]
        prediccion["corte_porcentaje"] = 100 * modelo["corte_alerta"]

    sitio = model_admin.admin_site
    request.current_app = sitio.name
    return TemplateResponse(
        request,
        "admin/academico/inscripcion/prediccion_anual_demo.html",
        {
            **sitio.each_context(request),
            "title": "Predicción anual de Matemática",
            "opts": model_admin.model._meta,
            "lista_url": reverse("admin:academico_inscripcion_changelist", current_app=sitio.name),
            "form": form,
            "modelo_disponible": modelo is not None,
            "prediccion": prediccion,
        },
    )


class SelectorXlsx(forms.ClearableFileInput):
    allow_multiple_selected = True


class ArchivosXlsxField(forms.Field):
    widget = SelectorXlsx(attrs={"accept": ".xlsx"})


class VistaPreviaMatematicaForm(forms.Form):
    archivo = ArchivosXlsxField(label="Archivos XLSX")
    gestion = forms.TypedChoiceField(
        label="Confirmar gestión", required=False, coerce=int, empty_value=None,
        choices=[("", "—"), (2024, 2024), (2025, 2025), (2026, 2026)],
    )
    grado = forms.TypedChoiceField(
        label="Confirmar grado", required=False, coerce=int, empty_value=None,
        choices=[("", "—"), *Curso.Grado.choices],
    )
    paralelo = forms.CharField(
        label="Confirmar paralelo", required=False,
        max_length=Curso._meta.get_field("paralelo").max_length,
    )


def previsualizar_archivo(archivo, confirmados):
    if not archivo.name.lower().endswith(".xlsx"):
        motivo = "Seleccione un archivo .xlsx."
    elif not archivo.size:
        motivo = "El archivo está vacío."
    elif archivo.size > MAX_XLSX:
        motivo = "El archivo supera el límite de 5 MB."
    else:
        resultado = previsualizar_xlsx(archivo, confirmados)
        coberturas = resultado["coberturas"]
        casos = [caso for cobertura in coberturas for caso in cobertura["casos_completos_t3"]]
        if casos:
            resultado["csv_t3"] = {
                "nombre": f"{PurePath(archivo.name).stem}-t1-t2-t3.csv",
                "contenido": codificar_csv_t3(casos),
            }
        elif any(cobertura["disponibilidad_t3"] is not None for cobertura in coberturas):
            resultado["sin_casos_completos_t3"] = True
        return resultado
    return {"incidencias": [("—", "—", motivo)]}


def codificar_csv_t3(casos):
    def texto_csv(valor):
        # Evita que una hoja de cálculo interprete un código o paralelo como fórmula.
        return "'" + valor if valor.lstrip().startswith(("=", "+", "-", "@")) else valor

    salida = StringIO(newline="")
    escritor = csv.writer(salida)
    escritor.writerow(("Gestión", "Grado", "Paralelo", "Código interno", "T1", "T2", "T3"))
    for gestion, grado, paralelo, codigo, t1, t2, t3 in casos:
        escritor.writerow((gestion, grado, texto_csv(paralelo), texto_csv(codigo), t1, t2, t3))
    return b64encode(salida.getvalue().encode("utf-8-sig")).decode("ascii")


def previsualizar_matematica(request, model_admin):
    form = VistaPreviaMatematicaForm()
    resultados = []
    if request.method == "POST":
        form = VistaPreviaMatematicaForm(request.POST, request.FILES)
        if form.is_valid():
            datos = form.cleaned_data
            confirmados = {
                "gestion": datos["gestion"],
                "grado": datos["grado"],
                "paralelo": datos["paralelo"].upper() or None,
            }
            resultados = [
                {"archivo": archivo.name, **previsualizar_archivo(archivo, confirmados)}
                for archivo in datos["archivo"]
            ]

    sitio = model_admin.admin_site
    request.current_app = sitio.name
    return TemplateResponse(
        request,
        "admin/academico/inscripcion/vista_previa_matematica.html",
        {
            **sitio.each_context(request),
            "title": "Vista previa XLSX de Matemática",
            "opts": model_admin.model._meta,
            "lista_url": reverse("admin:academico_inscripcion_changelist", current_app=sitio.name),
            "form": form,
            "resultados": resultados,
            "por_confirmar": any(resultado.get("por_confirmar") for resultado in resultados),
            "paralelos": sorted({
                cobertura["paralelo"]
                for resultado in resultados
                for cobertura in resultado.get("coberturas", ())
            }),
        },
    )
