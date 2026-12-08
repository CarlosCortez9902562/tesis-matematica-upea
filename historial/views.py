import time
import uuid
from pathlib import Path
from urllib.parse import quote, urlencode

from django.conf import settings
from django.contrib import messages
from cuentas.acceso import personal_requerido as staff_member_required, registros_para, cursos_para, comprobar_curso, documentos_para, perfil
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_GET, require_http_methods

from .forms import CargaForm, SeleccionForm, DocumentoForm, IntervencionForm, colegios_para
from .importacion import previsualizar, confirmar, entradas_t1
from .models import Documento, RegistroAnual
from .contenidos import FUENTE
from .planillas import planilla_curso
from .presentacion import fila_tablero, modelo_para, porcentaje_simulado, simulador_para
from .prediccion_institucional import cobertura_anual


def permiso(request, escritura=False, documento=False, intervencion=False):
    permisos = ['historial.view_registroanual']
    if escritura:
        permisos += ['historial.add_alumno', 'historial.add_registroanual', 'historial.change_registroanual']
    if documento:
        permisos += ['historial.add_documento']
    if intervencion:
        permisos += ['historial.add_intervencion']
    if not request.user.has_perms(permisos):
        raise PermissionDenied


def inicio_form(request):
    curso = cursos_para(request.user).first()
    if curso:
        return {'colegio': curso.unidad_id, 'gestion': curso.gestion.anio, 'grado': curso.curso.grado, 'paralelo': curso.curso.paralelo}
    colegio = colegios_para(request.user).first()
    return {'colegio': colegio.pk if colegio else '', 'gestion': 2026, 'grado': 5, 'paralelo': 'A'}


def permiso_complementos(request, previa):
    requeridos = []
    if previa.get('diagnosticos'):
        requeridos += ['historial.add_evaluacioncontenido', 'historial.change_evaluacioncontenido']
    if previa.get('encuestas'):
        requeridos += ['historial.add_contextoestudio', 'historial.change_contextoestudio']
    if not request.user.has_perms(requeridos):
        raise PermissionDenied


def enlace_tablero(previa):
    parametros = urlencode({'colegio': previa['colegio_id'], 'gestion': previa['gestion'],
                            'grado': previa['grado'], 'paralelo': previa['paralelo']})
    return f'{reverse("historial:tablero")}?{parametros}'


@staff_member_required
@require_GET
def tablero(request):
    permiso(request)
    form = SeleccionForm(request.GET if request.GET else inicio_form(request), usuario=request.user)
    filas = []
    seleccion = {}
    modelo = None
    cobertura_modelo = None
    simulador = None
    retirados = 0
    if form.is_valid():
        seleccion = form.cleaned_data
        modelo = modelo_para(seleccion['colegio'], seleccion['gestion'], seleccion['grado'], seleccion['paralelo'])
        if not modelo and not seleccion['colegio'].es_demostracion:
            cobertura_modelo = cobertura_anual(seleccion['colegio'], seleccion['gestion'])
            if request.user.is_superuser:
                simulador = simulador_para(seleccion['colegio'])
        registros = registros_para(request.user).filter(
            alumno__colegio=seleccion['colegio'], gestion=seleccion['gestion'],
            grado=seleccion['grado'], paralelo=seleccion['paralelo'],
        ).select_related('alumno').prefetch_related('evaluaciones')
        retirados = registros.filter(situacion='RETIRADO').count()
        if request.GET.get('retirados') != '1':
            registros = registros.exclude(situacion='RETIRADO')
        previos = {}
        for r in RegistroAnual.objects.filter(
            alumno__colegio=seleccion['colegio'], gestion__range=(seleccion['gestion']-2, seleccion['gestion']-1),
            alumno_id__in=registros.values_list('alumno_id', flat=True),
        ):
            previos.setdefault(r.alumno_id, []).append(r)
        for r in registros:
            historia = previos.get(r.alumno_id, [])
            fila = fila_tablero(r, historia, modelo)
            if request.GET.get('simular') == '1':
                fila['simulacion'] = porcentaje_simulado(simulador, r.t1)
            filas.append(fila)
    conteos = {'todos': len(filas), 'alerta': 0, 'sin_alerta': 0, 'pendiente': 0}
    for fila in filas:
        conteos[fila['estado']] += 1
    estado = request.GET.get('estado', 'todos')
    if estado not in conteos:
        estado = 'todos'
    busqueda = request.GET.get('q', '').strip().upper()
    visibles = [fila for fila in filas if (estado == 'todos' or fila['estado'] == estado)
                and busqueda in fila['registro'].alumno.codigo]
    trimestre = request.GET.get('trimestre', '1')
    if trimestre not in ('1', '2', '3'):
        trimestre = '1'
    resumen = {}
    for fila in visibles:
        for item in fila['diagnostico']:
            if item['trimestre'] != int(trimestre):
                continue
            grupo = resumen.setdefault(item['codigo'], {**item, 'fortaleza': 0, 'reforzar': 0, 'pendiente': 0})
            grupo[item['estado']] += 1
    parametros = dict(request.GET.items()) if request.GET else {}
    if seleccion:
        parametros.update(colegio=seleccion['colegio'].pk, gestion=seleccion['gestion'],
                          grado=seleccion['grado'], paralelo=seleccion['paralelo'])
    parametros.pop('estado', None)
    periodos = []
    for campo in ('t1', 't2', 't3', 'anual'):
        validas = sum(getattr(f['registro'], campo) is not None for f in visibles)
        periodos.append({'nombre': campo.upper(), 'validas': validas, 'total': len(visibles),
                         'porcentaje': 100 * validas / len(visibles) if visibles else None})
    anuales = [f['registro'].anual for f in visibles if f['registro'].anual is not None]
    bajas = sum(nota < 51 for nota in anuales)
    return render(request, 'historial/tablero.html', {
        'form': form, 'filas': visibles, 'seleccion': seleccion,
        'total': len(filas), 'con_t1': sum(f['registro'].t1 is not None for f in filas),
        'sin_historial': sum(f['anios'] == 0 for f in filas),
        'conteos': conteos, 'estado': estado, 'busqueda': busqueda, 'retirados': retirados,
        'incluir_retirados': request.GET.get('retirados') == '1',
        'simulacion_disponible': simulador is not None,
        'mostrando_simulacion': simulador is not None and request.GET.get('simular') == '1',
        'cobertura_modelo': cobertura_modelo, 'modelo_ficticio': modelo['datos_ficticios'] if modelo else None,
        'modelo_disponible': modelo is not None, 'corte': modelo['corte_alerta'] * 100 if modelo else None,
        'filtros_url': urlencode(parametros), 'trimestre': trimestre,
        'resumen_contenidos': list(resumen.values()), 'fuente': FUENTE,
        'periodos': periodos, 'anuales_validas': len(anuales), 'anuales_bajas': bajas,
        'porcentaje_anual': 100 * bajas / len(anuales) if anuales else None,
    })


@staff_member_required
@require_http_methods(['GET', 'POST'])
@sensitive_variables()
def cargar(request):
    permiso(request, escritura=True)
    inicial = inicio_form(request)
    if request.GET:
        seleccion = SeleccionForm(request.GET, usuario=request.user)
        if seleccion.is_valid():
            inicial = seleccion.cleaned_data
    form = CargaForm(initial=inicial, usuario=request.user)
    previa, token = None, ''
    pendientes = {k: v for k, v in request.session.get('cargas_historial', {}).items()
                  if time.time()-v.get('creada', 0) <= 1800}
    if request.method == 'POST' and request.POST.get('accion') == 'confirmar':
        token = request.POST.get('token', '')
        previa = pendientes.get(token)
        if not previa:
            messages.error(request, 'La vista previa venció o ya fue confirmada. Cargue el archivo de nuevo.')
            return redirect('historial:cargar')
        get_object_or_404(colegios_para(request.user), pk=previa['colegio_id'])
        unidad = get_object_or_404(colegios_para(request.user), pk=previa['colegio_id'])
        comprobar_curso(request.user, unidad, previa['gestion'], previa['grado'], previa['paralelo'])
        permiso_complementos(request, previa)
        entregas = []
        try:
            conteos = confirmar(previa, usuario=request.user, entregas=entregas)
        except ValidationError as error:
            messages.error(request, ' '.join(error.messages))
        else:
            pendientes.pop(token)
            request.session['cargas_historial'] = pendientes
            messages.success(request, f'Carga confirmada. Creados: {conteos["creados"]}. Actualizados: {conteos["actualizados"]}. Sin cambios: {conteos["iguales"]}.')
            if entregas:
                from cuentas.views import entregar
                return entregar(request, entregas, 'Carga confirmada y cuentas de estudiantes creadas', volver=enlace_tablero(previa))
            return redirect(enlace_tablero(previa))
    elif request.method == 'POST':
        form = CargaForm(request.POST, request.FILES, usuario=request.user)
        if form.is_valid():
            datos = form.cleaned_data
            try:
                previa = previsualizar(datos['archivo'], datos['colegio'], datos['gestion'], datos['grado'], datos['paralelo'])
            except ValidationError as error:
                form.add_error('archivo', error)
            else:
                permiso_complementos(request, previa)
                previa.update(creada=time.time(), grado=datos['grado'], paralelo=datos['paralelo'])
                # El curso selecciona el tablero de destino; cada fila declara su curso histórico.
                while len(pendientes) >= 3:
                    pendientes.pop(next(iter(pendientes)))
                token = uuid.uuid4().hex
                pendientes[token] = previa
                request.session['cargas_historial'] = pendientes
    return render(request, 'historial/cargar.html', {'form': form, 'previa': previa, 'token': token})


@staff_member_required
@require_GET
def plantilla(request):
    permiso(request)
    form = SeleccionForm(request.GET if request.GET else inicio_form(request), usuario=request.user)
    if not form.is_valid():
        raise Http404('Seleccione un colegio y un curso válidos.')
    datos = form.cleaned_data
    ejemplo = request.GET.get('ejemplo') == '1'
    if ejemplo and (
        not datos['colegio'].es_demostracion or datos['colegio'].codigo != 'DEMO-INTEGRADA'
        or datos['grado'] not in (4, 5, 6) or datos['gestion'] != 2026 or datos['paralelo'] not in ('A', 'B')
    ):
        raise Http404
    contenido = planilla_curso(datos['colegio'], datos['gestion'], datos['grado'], datos['paralelo'], ejemplo)
    nombre = f"Curso_{datos['grado']}{datos['paralelo']}_{datos['gestion']}"
    if ejemplo:
        nombre += '_FICTICIO'
    respuesta = HttpResponse(contenido, content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    respuesta['Content-Disposition'] = f"attachment; filename*=UTF-8''{quote(nombre + '.xlsx')}"
    return respuesta


@staff_member_required
@require_http_methods(['GET', 'POST'])
def ficha(request, pk):
    permiso(request, intervencion=request.method == 'POST')
    registro = get_object_or_404(registros_para(request.user).select_related('alumno__colegio', 'contexto_estudio').prefetch_related('evaluaciones'),
                                 pk=pk, alumno__colegio__in=colegios_para(request.user))
    form = IntervencionForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        obj = form.save(commit=False)
        obj.registro, obj.autor = registro, request.user
        obj.save()
        messages.success(request, 'Intervención registrada.')
        return redirect('historial:ficha', pk=registro.pk)
    historia = registro.alumno.registros.filter(gestion__lte=registro.gestion).order_by('gestion')
    anteriores = [r for r in historia if registro.gestion - 2 <= r.gestion < registro.gestion]
    colegio = registro.alumno.colegio
    modelo = modelo_para(colegio, registro.gestion, registro.grado, registro.paralelo)
    fila = fila_tablero(registro, anteriores, modelo)
    simulador = (
        simulador_para(colegio)
        if modelo is None and registro.t1 is not None and request.user.is_superuser
        else None
    )
    simulacion = porcentaje_simulado(simulador, registro.t1) if request.GET.get('simular') == '1' else None
    return render(request, 'historial/ficha.html', {'registro': registro, 'historia': historia,
        'form': form, 'entradas': entradas_t1(registro),
        'fila': fila, 'simulacion': simulacion, 'simulacion_disponible': simulador is not None, 'contexto': getattr(registro, 'contexto_estudio', None), 'fuente': FUENTE,
        'intervenciones': registro.intervenciones.select_related('autor')
        if request.user.has_perm('historial.view_intervencion') else []})


@staff_member_required
@require_http_methods(['GET', 'POST'])
def documentos(request, colegio_id):
    permiso(request, documento=request.method == 'POST')
    if not request.user.has_perm('historial.view_documento'):
        raise PermissionDenied
    colegio = get_object_or_404(colegios_para(request.user), pk=colegio_id)
    form = DocumentoForm(request.POST or None, request.FILES or None, usuario=request.user, colegio=colegio)
    if request.method == 'POST' and form.is_valid():
        obj = form.save(commit=False)
        obj.colegio, obj.autor = colegio, request.user
        obj.nombre_original = Path(form.cleaned_data['archivo'].name).name[:255]
        obj.save()
        messages.success(request, 'Documento guardado para la unidad educativa seleccionada.')
        return redirect('historial:documentos', colegio_id=colegio.pk)
    return render(request, 'historial/documentos.html', {'colegio': colegio, 'form': form,
                                                       'documentos': documentos_para(request.user).filter(colegio=colegio)})


@staff_member_required
@require_GET
def descargar_documento(request, pk):
    permiso(request)
    if not request.user.has_perm('historial.view_documento'):
        raise PermissionDenied
    obj = get_object_or_404(documentos_para(request.user), pk=pk)
    respuesta = FileResponse(obj.archivo.open('rb'), as_attachment=True, filename=obj.nombre_original,
                            content_type='application/octet-stream')
    respuesta['X-Content-Type-Options'] = 'nosniff'
    return respuesta
