from io import BytesIO
from secrets import token_urlsafe
from zipfile import ZipFile

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from cuentas.acceso import personal_requerido
from .forms import SeleccionForm
from .importacion import ERRORES_XLSX, leer_hoja
from .models import Autoevaluacion, RegistroAnual, UnidadEducativa
from .preguntas import ESCALA, preguntas

CAMPOS = ('Formato', 'Unidad', 'Gestión', 'Grado', 'Paralelo', 'Trimestre')


def nomina(datos):
    return RegistroAnual.objects.filter(alumno__colegio=datos['colegio'], gestion=datos['gestion'],
        grado=datos['grado'], paralelo=datos['paralelo']).exclude(situacion='RETIRADO').select_related('alumno')


def contexto(datos, trimestre):
    return ('APT-1', datos['colegio'].codigo, datos['gestion'], datos['grado'], datos['paralelo'], trimestre)


def columnas(grado):
    return ['Código del estudiante'] + [f'{clave} · {texto}' for clave, _, texto in preguntas(grado)]


def generar(datos, trimestre):
    libro = Workbook()
    hoja = libro.active
    hoja.title = 'Respuestas'
    hoja.append(columnas(datos['grado']))
    for codigo in nomina(datos).order_by('alumno__codigo').values_list('alumno__codigo', flat=True):
        hoja.append([codigo])
        hoja.cell(hoja.max_row, 1).data_type = 's'
    hoja.freeze_panes = 'B2'
    hoja.row_dimensions[1].height = 85
    for i in range(1, 11):
        hoja.column_dimensions[get_column_letter(i)].width = 24
    lista = DataValidation(type='list', formula1='"' + ','.join(ESCALA) + '"', allow_blank=True)
    lista.showErrorMessage = True
    lista.error = 'Elige una frecuencia de la lista.'
    hoja.add_data_validation(lista)
    lista.add('B2:J1501')
    meta = libro.create_sheet('Curso')
    meta.append(CAMPOS)
    meta.append(contexto(datos, trimestre))
    meta['B2'].data_type = 's'
    guia = libro.create_sheet('Guía')
    guia.append(['Referencia', 'Orientación'])
    guia.append(['Consigna', 'Al hacer ejercicios por tu cuenta, ¿con qué frecuencia puedes realizar cada acción?'])
    guia.append(['Escala', ' · '.join(ESCALA)])
    guia.append(['Sin respuesta', 'Deja en blanco los contenidos que aún no trabajaste. El vacío conserva la respuesta previa.'])
    guia.append(['Lectura', 'Las respuestas describen la percepción del estudiante y orientan la revisión con su docente.'])
    guia.append(['Fuente', 'Planes y Programas de Educación Secundaria Comunitaria Productiva, Matemática, pp. 39–45. Preguntas de elaboración propia.'])
    for clave, tema, texto in preguntas(datos['grado']):
        guia.append([clave + ' · ' + tema, texto])
    guia.column_dimensions['A'].width = 31
    guia.column_dimensions['B'].width = 105
    for pagina in libro:
        for c in pagina[1]:
            c.font = Font(bold=True, color='FFFFFF')
            c.fill = PatternFill('solid', fgColor='165B50')
            c.alignment = Alignment(wrap_text=True, vertical='center')
    salida = BytesIO()
    libro.save(salida)
    return salida.getvalue()


def leer(archivo, datos, trimestre):
    if not archivo or not archivo.name.lower().endswith('.xlsx') or not 0 < archivo.size <= 5*1024**2:
        raise ValidationError('Selecciona una planilla XLSX de aptitudes de hasta 5 MB.')
    codigos = set(nomina(datos).values_list('alumno__codigo', flat=True))
    filas, vistos = {}, set()
    try:
        with ZipFile(archivo) as paquete:
            if sum(i.file_size for i in paquete.infolist()) > 30*1024**2:
                raise ValidationError('El libro supera el tamaño admitido.')
        archivo.seek(0)
        libro = load_workbook(archivo, read_only=True, data_only=False, keep_links=False)
        try:
            meta = list(leer_hoja(libro['Curso'], CAMPOS, 1))
            if len(meta) != 1 or tuple(meta[0][1] or ()) != contexto(datos, trimestre):
                raise ValidationError('El archivo corresponde a otra unidad, curso, gestión o trimestre.')
            for numero, valores in leer_hoja(libro['Respuestas'], tuple(columnas(datos['grado'])), 1500):
                if valores is None:
                    raise ValidationError(f'Fila {numero}. Transcribe las respuestas sin fórmulas.')
                codigo = str(valores[0] or '').strip().upper()
                if codigo not in codigos or codigo in vistos:
                    raise ValidationError(f'Fila {numero}. Código duplicado o sin inscripción activa en el curso.')
                vistos.add(codigo)
                respuestas = {}
                for i, valor in enumerate(valores[1:], 1):
                    if valor is None:
                        continue
                    if valor not in ESCALA:
                        raise ValidationError(f'Fila {numero}, P{i}. Selecciona una frecuencia de la lista.')
                    respuestas[f'P{i}'] = valor
                if respuestas:
                    filas[codigo] = respuestas
        finally:
            libro.close()
    except ERRORES_XLSX as error:
        raise ValidationError('Usa el archivo de aptitudes descargado para el grado seleccionado.') from error
    if not filas:
        raise ValidationError('Completa al menos una respuesta.')
    return filas


@personal_requerido
@require_http_methods(['GET', 'POST'])
def aptitudes(request):
    confirmar = request.method == 'POST' and request.POST.get('accion') == 'confirmar'
    previo = request.session.get('aptitudes_pendientes') or {}
    if confirmar and (not previo or previo.get('token') != request.POST.get('token')):
        raise Http404
    seleccion = previo['seleccion'] if confirmar else (request.POST if request.method == 'POST' else request.GET)
    form = SeleccionForm(seleccion, usuario=request.user)
    if not form.is_valid() or not request.user.has_perm('historial.view_registroanual'):
        raise PermissionDenied
    datos = form.cleaned_data
    periodo = seleccion.get('trimestre')
    if periodo not in ('1','2','3'):
        raise Http404
    trimestre = int(periodo)
    if request.method == 'GET':
        respuesta = HttpResponse(generar(datos, trimestre), content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        respuesta['Content-Disposition'] = f'attachment; filename="Aptitudes_{datos["grado"]}_{datos["gestion"]}_T{trimestre}.xlsx"'
        return respuesta
    if not request.user.has_perms(['historial.add_autoevaluacion', 'historial.change_autoevaluacion']):
        raise PermissionDenied
    try:
        if confirmar:
            with transaction.atomic():
                UnidadEducativa.objects.select_for_update().get(pk=datos['colegio'].pk)
                request.user.refresh_from_db()
                if not SeleccionForm(seleccion, usuario=request.user).is_valid():
                    raise PermissionDenied
                alumnos = {r.alumno.codigo:r for r in nomina(datos).select_for_update()}
                for codigo, respuestas in previo['filas'].items():
                    if codigo not in alumnos:
                        raise ValidationError('Cambió la inscripción. Revisa el archivo nuevamente.')
                    registro = alumnos[codigo]
                    auto, _ = Autoevaluacion.objects.get_or_create(registro=registro, grado=datos['grado'], trimestre=trimestre)
                    auto.respuestas.update(respuestas)
                    auto.save(update_fields=['respuestas'])
            request.session.pop('aptitudes_pendientes', None)
            messages.success(request, 'Se guardaron las respuestas de aptitudes del curso.')
            return redirect('historial:cargar')
        filas = leer(request.FILES.get('aptitudes'), datos, trimestre)
    except ValidationError as error:
        messages.error(request, ' '.join(error.messages))
        return redirect('historial:cargar')
    token = token_urlsafe(24)
    request.session['aptitudes_pendientes'] = {'seleccion': {k:seleccion[k] for k in ('colegio','grado','gestion','paralelo','trimestre')}, 'filas':filas, 'token':token}
    return render(request, 'historial/revisar_aptitudes.html', {'filas':filas,'token':token,'datos':datos,'trimestre':trimestre})
