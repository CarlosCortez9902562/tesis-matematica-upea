from django import forms
from django.conf import settings
from django.shortcuts import render
from django.urls import path
from django.views.decorators.http import require_http_methods

from academico.importacion_matematica import MAX_XLSX, previsualizar_xlsx
from academico.views import ArchivosXlsxField, PrediccionAnualDemoForm, codificar_csv_t3
from historial.models import CursoUnidad, RegistroAnual
from scripts.modelo_anual_demo import RUTA_MODELO, cargar_modelo, predecir_demo
from .acceso import cursos_para, personal_requerido


class HerramientaForm(forms.Form):
    curso = forms.ModelChoiceField(label='Código de curso y gestión escolar', queryset=CursoUnidad.objects.none())
    archivos = ArchivosXlsxField(label='Cargar boletín o centralizador', required=False)
    archivo_demo = forms.BooleanField(label='El archivo contiene exclusivamente datos ficticios de demostración', required=False)

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['curso'].queryset = cursos_para(usuario)


def leer_archivos(archivos, curso):
    inscripciones = dict((codigo, (grado, paralelo)) for codigo, grado, paralelo in RegistroAnual.objects.filter(
        alumno__colegio=curso.unidad, gestion=curso.gestion.anio, curso_unidad=curso,
    ).exclude(situacion='RETIRADO').values_list('alumno__codigo', 'grado', 'paralelo'))
    contexto = {'grupo': (curso.gestion.anio, curso.curso.grado, curso.curso.paralelo), 'inscripciones': inscripciones}
    confirmados = dict(zip(('gestion', 'grado', 'paralelo'), contexto['grupo']))
    resultados = []
    for archivo in archivos:
        if not archivo.name.lower().endswith('.xlsx') or not 0 < archivo.size <= MAX_XLSX:
            resultado = {'incidencias': [('—', '—', 'Seleccione un archivo XLSX de hasta 5 MB.')], 'filas': []}
        else:
            resultado = previsualizar_xlsx(archivo, confirmados, contexto=contexto)
            casos = [caso for cobertura in resultado['coberturas'] for caso in cobertura['casos_completos_t3']]
            if casos:
                resultado['csv_t3'] = codificar_csv_t3(casos)
        resultados.append({'archivo': archivo.name, **resultado})
    return resultados


@personal_requerido
@require_http_methods(['GET', 'POST'])
def herramienta(request, simulacion=False):
    if not request.user.has_perm('historial.view_registroanual'):
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    inicial = {'curso': cursos_para(request.user).first()}
    form = HerramientaForm(request.POST if request.method == 'POST' else None, request.FILES or None, usuario=request.user, initial=inicial)
    nota_form = PrediccionAnualDemoForm(request.POST if request.method == 'POST' and request.POST.get('accion') == 'simular' else None)
    resultados, prediccion, curso = [], None, None
    modelo = cargar_modelo(getattr(settings, 'MODELO_ANUAL_DEMO_RUTA', RUTA_MODELO))
    habilitado = False
    if request.method == 'POST' and form.is_valid():
        curso = form.cleaned_data['curso']
        habilitado = bool(curso.unidad.es_demostracion and getattr(settings, 'MODO_DEMOSTRACION', False) and modelo)
        if request.FILES or request.POST.get('origen') == 'archivo':
            habilitado = habilitado and form.cleaned_data['archivo_demo']
        if request.POST.get('accion') == 'simular':
            if nota_form.is_valid() and habilitado:
                prediccion = predecir_demo(modelo, nota_form.cleaned_data['t1'])
                prediccion['porcentaje'] = prediccion['probabilidad'] * 100
        elif request.FILES:
            resultados = leer_archivos(request.FILES.getlist('archivos'), curso)
        elif not simulacion:
            form.add_error('archivos', 'Seleccione al menos un archivo.')
    return render(request, 'cuentas/herramienta.html', {
        'titulo': 'Predicción anual de Matemática' if simulacion else 'Vista previa XLSX de Matemática',
        'form': form, 'nota_form': nota_form, 'resultados': resultados, 'prediccion': prediccion,
        'curso': curso, 'simulacion': simulacion, 'habilitado': habilitado,
        'modelo': modelo, 'corte': modelo['corte_alerta'] * 100 if modelo else None,
    })


urlpatterns = [
    path('matematica/vista-previa/', herramienta, name='vista_previa'),
    path('matematica/prediccion-anual/', herramienta, {'simulacion': True}, name='prediccion'),
]
