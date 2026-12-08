import time
import uuid
from io import BytesIO

from django import forms
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_http_methods
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from zipfile import ZipFile, BadZipFile

from historial.importacion import entero, leer_hoja, texto, ERRORES_XLSX
from historial.models import Alumno, RegistroAnual
from .acceso import cursos_para, personal_requerido, perfil, unidades_para
from .forms import PersonaForm
from .services import crear_curso, crear_persona
from .views import entregar


CABECERAS = {'CURSOS': ('Código de curso', 'Grado', 'Paralelo'),
             'DOCENTES': ('Código', 'Nombres'), 'ESTUDIANTES': ('Código', 'Nombres')}


class CatalogoForm(PersonaForm):
    tipo = forms.ChoiceField(choices=[('ESTUDIANTES', 'Estudiantes'), ('DOCENTES', 'Docentes'), ('CURSOS', 'Cursos')])
    gestion = forms.IntegerField(label='Gestión escolar', min_value=1900, max_value=2100, initial=2026)
    archivo = forms.FileField(required=False, widget=forms.ClearableFileInput(attrs={'accept': '.xlsx'}))

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, usuario=usuario, **kwargs)
        for campo in ('rol', 'codigo', 'nombres'):
            self.fields.pop(campo)
        if perfil(usuario) == 'DOCENTE':
            self.fields['tipo'].choices = [('ESTUDIANTES', 'Estudiantes'), ('CURSOS', 'Cursos')]

    def clean(self):
        # La validación de persona individual no se aplica al catálogo de cursos.
        datos = forms.Form.clean(self)
        curso = datos.get('curso')
        unidad = datos.get('unidad')
        if datos.get('tipo') != 'CURSOS' and not curso:
            self.add_error('curso', 'Selecciona el curso inicial para este lote.')
        if curso and unidad and (curso.unidad_id != unidad.pk or curso.gestion.anio != datos.get('gestion')):
            self.add_error('curso', 'El curso debe coincidir con la unidad y la gestión seleccionadas.')
        return datos


def plantilla_catalogo(tipo):
    libro = Workbook()
    hoja = libro.active
    hoja.title = 'Catalogo'
    hoja.append(CABECERAS[tipo])
    for celda in hoja[1]:
        celda.font = Font(bold=True, color='FFFFFF')
        celda.fill = PatternFill('solid', fgColor='233E50')
    for col in ('A', 'B', 'C'):
        hoja.column_dimensions[col].width = 32
    instrucciones = libro.create_sheet('Instrucciones')
    instrucciones.append(['Tipo de catálogo', tipo])
    instrucciones.append(['Ámbito', 'La unidad, gestión y curso inicial se fijan en la pantalla.'])
    instrucciones.append(['Identidad', 'Código en mayúsculas. Una fila por identidad. Las recargas reutilizan la cuenta.'])
    instrucciones.column_dimensions['B'].width = 110
    salida = BytesIO()
    libro.save(salida)
    return salida.getvalue()


def revisar(archivo, tipo, unidad, gestion, curso, usuario):
    if not archivo.name.lower().endswith('.xlsx') or not 0 < archivo.size <= 5 * 1024**2:
        raise ValidationError('Selecciona un XLSX de hasta 5 MB.')
    libro = None
    filas, errores, vistos = [], [], set()
    grupos = set()
    try:
        with ZipFile(archivo) as paquete:
            if sum(i.file_size for i in paquete.infolist()) > 25 * 1024**2:
                raise ValidationError('El contenido del archivo supera el límite permitido.')
        archivo.seek(0)
        libro = load_workbook(archivo, read_only=True, data_only=False, keep_links=False)
        if 'Catalogo' not in libro.sheetnames:
            raise ValidationError('Usa la hoja Catalogo de la plantilla descargada.')
        for numero, valores in leer_hoja(libro['Catalogo'], CABECERAS[tipo], 1000):
            try:
                if valores is None:
                    raise ValueError('Transcribe los valores sin fórmulas.')
                codigo = texto(valores[0], 30 if tipo != 'CURSOS' else 80, 'Código', True).upper()
                if codigo in vistos:
                    raise ValueError('Código duplicado en el lote.')
                vistos.add(codigo)
                fila = {'codigo': codigo, 'numero': numero}
                if tipo == 'CURSOS':
                    fila.update(grado=entero(valores[1], 1, 6, 'Grado'), paralelo=texto(valores[2], 1, 'Paralelo', True).upper())
                    if fila['paralelo'] not in ('A', 'B'):
                        raise ValueError('Utiliza paralelo A o B.')
                    grupo = (fila['grado'], fila['paralelo'])
                    if grupo in grupos:
                        raise ValueError('Este grado y paralelo ya aparece en otra fila del lote.')
                    grupos.add(grupo)
                    from historial.models import CursoUnidad
                    if CursoUnidad.objects.filter(unidad=unidad, gestion__anio=gestion, codigo=codigo).exclude(
                        curso__grado=grupo[0], curso__paralelo=grupo[1],
                    ).exists():
                        raise ValueError('Este código identifica otro curso de la gestión.')
                    existente = CursoUnidad.objects.filter(unidad=unidad, gestion__anio=gestion, curso__grado=fila['grado'], curso__paralelo=fila['paralelo']).first()
                    fila['accion'] = 'Reutilizar curso' if existente else 'Crear curso'
                    if existente and perfil(usuario) == 'DOCENTE' and not cursos_para(usuario).filter(pk=existente.pk).exists():
                        raise ValueError('Solicita al director la asignación de este curso existente.')
                    if existente and existente.codigo != codigo:
                        raise ValueError('El grado y paralelo ya tienen otro código de curso.')
                else:
                    fila['nombres'] = texto(valores[1], 150, 'Nombres')
                    from django.contrib.auth import get_user_model
                    existente = get_user_model().objects.filter(unidad=unidad, codigo=codigo).first()
                    esperado = 'DOCENTE' if tipo == 'DOCENTES' else 'ESTUDIANTE'
                    if existente and existente.perfil != esperado:
                        raise ValueError('El código ya pertenece a otro perfil.')
                    if tipo == 'ESTUDIANTES':
                        inscripcion = RegistroAnual.objects.filter(alumno__colegio=unidad, alumno__codigo=codigo, gestion=gestion).first()
                        if inscripcion and (inscripcion.grado, inscripcion.paralelo) != (curso.curso.grado, curso.curso.paralelo):
                            raise ValueError('El estudiante ya está inscrito en otro curso de esta gestión.')
                    fila['accion'] = 'Reutilizar identidad y cuenta' if existente else 'Crear identidad y cuenta'
                filas.append(fila)
            except ValueError as error:
                errores.append({'fila': numero, 'mensaje': str(error)})
    except ERRORES_XLSX as error:
        raise ValidationError('No fue posible leer el catálogo XLSX.') from error
    finally:
        if libro:
            libro.close()
    if not filas and not errores:
        raise ValidationError('Completa las filas del catálogo.')
    return filas, errores


@personal_requerido
@never_cache
@require_http_methods(['GET', 'POST'])
@sensitive_variables()
def catalogos(request):
    inicial = {'unidad': request.user.unidad_id, 'gestion': 2026}
    form = CatalogoForm(request.POST if request.method == 'POST' else None, request.FILES or None, usuario=request.user, initial=inicial)
    previa, token = None, ''
    if request.method == 'POST' and request.POST.get('accion') == 'confirmar':
        token = request.POST.get('token', '')
        previa = request.session.get('catalogos', {}).get(token)
        if not previa or time.time() - previa['creada'] > 1800 or previa['errores']:
            messages.error(request, 'Genera una nueva vista previa del catálogo.')
            return redirect('cuentas:catalogos')
        datos_form = {**previa['seleccion'], 'tipo': previa['tipo']}
        validacion = CatalogoForm(datos_form, usuario=request.user)
        if not validacion.is_valid():
            from django.core.exceptions import PermissionDenied
            raise PermissionDenied
        datos = validacion.cleaned_data
        entregas = []
        try:
            with transaction.atomic():
                for fila in previa['filas']:
                    if previa['tipo'] == 'CURSOS':
                        crear_curso(request.user, datos['unidad'], datos['gestion'], fila['grado'], fila['paralelo'], fila['codigo'])
                    else:
                        rol = 'DOCENTE' if previa['tipo'] == 'DOCENTES' else 'ESTUDIANTE'
                        cuenta, entrega = crear_persona(request.user, datos['unidad'], rol, fila['codigo'], fila['nombres'], datos['curso'])
                        if entrega:
                            entregas.append(entrega)
        except ValidationError as error:
            form.add_error(None, ' '.join(error.messages))
        else:
            pendientes = request.session.get('catalogos', {})
            pendientes.pop(token, None)
            request.session['catalogos'] = pendientes
            return entregar(request, entregas, 'Lote confirmado y credenciales iniciales')
    elif request.method == 'POST' and form.is_valid():
        datos = form.cleaned_data
        if request.POST.get('accion') == 'plantilla':
            respuesta = HttpResponse(plantilla_catalogo(datos['tipo']), content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
            respuesta['Content-Disposition'] = f'attachment; filename="Catalogo_{datos["tipo"]}.xlsx"'
            return respuesta
        if not datos['archivo']:
            form.add_error('archivo', 'Selecciona el catálogo completado.')
        else:
            try:
                filas, errores = revisar(datos['archivo'], datos['tipo'], datos['unidad'], datos['gestion'], datos['curso'], request.user)
            except ValidationError as error:
                form.add_error('archivo', error)
            else:
                seleccion = {'unidad': datos['unidad'].pk, 'gestion': datos['gestion'], 'curso': datos['curso'].pk if datos['curso'] else ''}
                previa = {'tipo': datos['tipo'], 'seleccion': seleccion, 'filas': filas, 'errores': errores, 'creada': time.time()}
                token = uuid.uuid4().hex
                pendientes = {k: v for k, v in request.session.get('catalogos', {}).items() if time.time() - v['creada'] <= 1800}
                while len(pendientes) >= 3:
                    pendientes.pop(next(iter(pendientes)))
                pendientes[token] = previa
                request.session['catalogos'] = pendientes
    return render(request, 'cuentas/catalogos.html', {'form': form, 'previa': previa, 'token': token})
