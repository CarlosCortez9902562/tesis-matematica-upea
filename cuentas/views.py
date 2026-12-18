from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash, get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.core.exceptions import ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables
from django.views.decorators.http import require_http_methods, require_POST

from historial.models import AsignacionDocente, CursoUnidad, RegistroAnual
from historial.presentacion import fila_tablero, modelo_para
from .acceso import cursos_para, exigir, perfil, personal_requerido, registros_para, unidades_para
from .forms import AccesoForm, AsignacionForm, CambioCursoForm, CuentaEdicionForm, CursoEdicionForm, CursoForm, PerfilForm, PersonaForm, UnidadEdicionForm, UnidadForm
from .services import baja_cuenta, crear_curso, crear_persona, crear_unidad, restablecer, validar_director, validar_retiro_docente, validar_reactivacion


@never_cache
@sensitive_post_parameters()
@require_http_methods(['GET', 'POST'])
def acceso(request):
    if request.user.is_authenticated:
        return redirect('cuentas:inicio')
    form = AccesoForm(request, data=request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        login(request, form.get_user())
        return redirect('cuentas:inicio')
    return render(request, 'cuentas/acceso.html', {'form': form})


@require_POST
def salir(request):
    logout(request)
    return redirect('cuentas:acceso')


@login_required
@never_cache
@sensitive_post_parameters()
@require_http_methods(['GET', 'POST'])
def cambiar_clave(request):
    form = PasswordChangeForm(request.user, request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        usuario = form.save()
        usuario.cambiar_clave = False
        usuario.save(update_fields=['cambiar_clave'])
        update_session_auth_hash(request, usuario)
        return redirect('cuentas:inicio')
    return render(request, 'cuentas/formulario.html', {'form': form, 'titulo': 'Cambiar mi contraseña', 'ayuda': 'Elige una contraseña personal para continuar.', 'boton': 'Guardar contraseña'})


@login_required
def inicio(request):
    destinos = {'ADMIN': 'cuentas:administracion', 'DIRECTOR': 'cuentas:direccion',
                'DOCENTE': 'cuentas:docencia', 'ESTUDIANTE': 'cuentas:mi_seguimiento'}
    if perfil(request.user) not in destinos:
        return render(request, 'cuentas/pendiente.html', status=403)
    return redirect(destinos[perfil(request.user)])


@personal_requerido
def panel_personal(request, rol):
    exigir(request, (rol,))
    nombres = {'ADMIN': 'Administración general', 'DIRECTOR': 'Dirección de unidad educativa', 'DOCENTE': 'Mis cursos de Matemática'}
    return render(request, 'cuentas/panel.html', {
        'titulo': nombres[rol], 'cursos': cursos_para(request.user),
        'unidades': unidades_para(request.user), 'registros': registros_para(request.user).count(),
    })


@sensitive_variables()
def entregar(request, entregas, titulo='Credenciales iniciales', volver=None):
    respuesta = render(request, 'cuentas/credenciales.html', {'entregas': [e for e in entregas if e], 'titulo': titulo, 'volver': volver})
    respuesta['Cache-Control'] = 'no-store, private'
    respuesta['Pragma'] = 'no-cache'
    return respuesta


@personal_requerido
@never_cache
@require_http_methods(['GET', 'POST'])
@sensitive_variables()
def unidad_nueva(request):
    exigir(request, ('ADMIN',))
    form = UnidadForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        try:
            unidad, entrega = crear_unidad(request.user, **form.cleaned_data)
        except ValidationError as error:
            form.add_error(None, ' '.join(error.messages))
        else:
            return entregar(request, [entrega], f'Unidad {unidad.nombre} y primer director registrados')
    return render(request, 'cuentas/formulario.html', {'form': form, 'titulo': 'Registrar unidad y primer director', 'boton': 'Registrar unidad'})


@personal_requerido
@require_http_methods(['GET', 'POST'])
def curso_nuevo(request):
    form = CursoForm(request.POST if request.method == 'POST' else None, usuario=request.user)
    if request.method == 'POST' and form.is_valid():
        try:
            curso = crear_curso(request.user, **form.cleaned_data)
        except ValidationError as error:
            form.add_error(None, ' '.join(error.messages))
        else:
            messages.success(request, f'Curso disponible: {curso}')
            return redirect('cuentas:academico')
    return render(request, 'cuentas/formulario.html', {'form': form, 'titulo': 'Registrar curso de Matemática', 'boton': 'Guardar curso'})


@personal_requerido
@never_cache
@require_http_methods(['GET', 'POST'])
@sensitive_variables()
def persona_nueva(request):
    form = PersonaForm(request.POST if request.method == 'POST' else None, usuario=request.user)
    if request.method == 'POST' and form.is_valid():
        try:
            cuenta, entrega = crear_persona(request.user, **form.cleaned_data)
        except ValidationError as error:
            form.add_error(None, ' '.join(error.messages))
        else:
            if entrega:
                return entregar(request, [entrega])
            messages.success(request, f'Se reutilizó la identidad de {cuenta.codigo} y su cuenta existente.')
            return redirect('cuentas:academico')
    return render(request, 'cuentas/formulario.html', {'form': form, 'titulo': 'Registrar persona e inscripción o asignación', 'boton': 'Registrar'})


@personal_requerido
def academico(request):
    unidades = unidades_para(request.user)
    cuentas = get_user_model().objects.filter(unidad__in=unidades).exclude(perfil='ESTUDIANTE')
    if perfil(request.user) == 'DOCENTE':
        cuentas = cuentas.filter(pk=request.user.pk)
    cursos = cursos_para(request.user)
    if perfil(request.user) in ('ADMIN', 'DIRECTOR'):
        cursos = CursoUnidad.objects.filter(unidad__in=unidades).select_related('unidad', 'curso', 'gestion')
    return render(request, 'cuentas/academico.html', {
        'unidades': unidades, 'cursos': cursos, 'personal': cuentas,
        'inscripciones': registros_para(request.user).select_related('alumno', 'curso_unidad').order_by('-gestion', 'alumno__codigo'),
        'asignaciones': AsignacionDocente.objects.filter(curso__in=cursos_para(request.user)).select_related('docente', 'curso'),
    })


@personal_requerido
def cuentas(request):
    exigir(request, ('ADMIN',))
    return render(request, 'cuentas/cuentas.html', {'cuentas': get_user_model().objects.select_related('unidad').order_by('username')})


@personal_requerido
@never_cache
@require_http_methods(['GET', 'POST'])
@sensitive_variables()
def cuenta_editar(request, pk):
    exigir(request, ('ADMIN',))
    cuenta = get_object_or_404(get_user_model(), pk=pk)
    form = CuentaEdicionForm(request.POST if request.method == 'POST' else None, instance=cuenta)
    if request.method == 'POST':
        if request.POST.get('accion') == 'restablecer':
            try:
                entrega = restablecer(request.user, cuenta)
            except ValidationError as error:
                form.add_error(None, ' '.join(error.messages))
            else:
                return entregar(request, [entrega], 'Contraseña temporal restablecida')
        elif request.POST.get('accion') == 'baja':
            try:
                baja_cuenta(request.user, cuenta)
            except ValidationError as error:
                form.add_error(None, ' '.join(error.messages))
            else:
                messages.success(request, 'Cuenta desactivada y vínculos históricos conservados.')
                return redirect('cuentas:cuentas')
        elif form.is_valid():
            try:
                with transaction.atomic():
                    if cuenta.unidad_id:
                        from historial.models import UnidadEducativa
                        UnidadEducativa.objects.select_for_update().get(pk=cuenta.unidad_id)
                    anterior = get_user_model().objects.select_for_update().get(pk=pk)
                    if anterior.is_active and not form.cleaned_data['is_active']:
                        validar_director(anterior)
                    if not anterior.is_active and form.cleaned_data['is_active']:
                        validar_reactivacion(anterior)
                    form.save()
            except ValidationError as error:
                form.add_error(None, ' '.join(error.messages))
            else:
                messages.success(request, 'Cuenta actualizada.')
                return redirect('cuentas:cuentas')
    return render(request, 'cuentas/cuenta_editar.html', {'form': form, 'cuenta': cuenta})


@personal_requerido
@require_http_methods(['GET', 'POST'])
def asignar(request):
    exigir(request, ('ADMIN', 'DIRECTOR'))
    form = AsignacionForm(request.POST if request.method == 'POST' else None, usuario=request.user)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            curso = form.cleaned_data['curso']
            from historial.models import UnidadEducativa
            UnidadEducativa.objects.select_for_update().get(pk=curso.unidad_id)
            AsignacionDocente.objects.update_or_create(docente=form.cleaned_data['docente'], curso=curso, defaults={'activa': True})
        return redirect('cuentas:academico')
    return render(request, 'cuentas/formulario.html', {'form': form, 'titulo': 'Asignar docente a curso', 'boton': 'Guardar asignación'})


@personal_requerido
@require_POST
@transaction.atomic
def retirar(request, tipo, pk):
    exigir(request, ('ADMIN', 'DIRECTOR'))
    if tipo == 'curso':
        objeto = get_object_or_404(cursos_para(request.user), pk=pk)
        from historial.models import UnidadEducativa
        UnidadEducativa.objects.select_for_update().get(pk=objeto.unidad_id)
        try:
            validar_retiro_docente(objeto)
        except ValidationError as error:
            messages.error(request, error.messages[0])
            return redirect('cuentas:academico')
        objeto.activo = False
        objeto.save(update_fields=['activo'])
    elif tipo == 'asignacion':
        objeto = get_object_or_404(AsignacionDocente.objects.filter(curso__in=cursos_para(request.user)), pk=pk)
        from historial.models import UnidadEducativa
        UnidadEducativa.objects.select_for_update().get(pk=objeto.curso.unidad_id)
        try:
            validar_retiro_docente(objeto.curso, objeto.docente)
        except ValidationError as error:
            messages.error(request, error.messages[0])
            return redirect('cuentas:academico')
        objeto.activa = False
        objeto.save(update_fields=['activa'])
    elif tipo == 'inscripcion':
        objeto = get_object_or_404(registros_para(request.user), pk=pk)
        from historial.models import UnidadEducativa
        UnidadEducativa.objects.select_for_update().get(pk=objeto.alumno.colegio_id)
        objeto.situacion = 'RETIRADO'
        objeto.save(update_fields=['situacion'])
    else:
        from django.http import Http404
        raise Http404
    return redirect('cuentas:academico')


@login_required
def mi_seguimiento(request):
    exigir(request, ('ESTUDIANTE',))
    registros = registros_para(request.user).prefetch_related('evaluaciones').select_related('alumno__colegio', 'contexto_estudio').order_by('-gestion')
    registro = registros.filter(gestion=request.GET.get('gestion')).first() if request.GET.get('gestion', '').isdigit() else registros.first()
    fila = fila_tablero(registro, list(registros.filter(gestion__lt=registro.gestion)), modelo_para(registro.alumno.colegio)) if registro else None
    return render(request, 'cuentas/estudiante.html', {'registro': registro, 'fila': fila, 'registros': registros})


@personal_requerido
@require_http_methods(['GET', 'POST'])
def curso_editar(request, pk):
    exigir(request, ('ADMIN', 'DIRECTOR'))
    curso = get_object_or_404(CursoUnidad.objects.filter(unidad__in=unidades_para(request.user)), pk=pk)
    form = CursoEdicionForm(request.POST if request.method == 'POST' else None, instance=curso)
    if request.method == 'POST' and form.is_valid():
        form.instance.codigo = form.instance.codigo.strip().upper()
        try:
            with transaction.atomic():
                from historial.models import UnidadEducativa
                UnidadEducativa.objects.select_for_update().get(pk=curso.unidad_id)
                if not form.cleaned_data['activo']:
                    validar_retiro_docente(curso)
                form.instance.full_clean()
                form.save()
        except ValidationError as error:
            form.add_error(None, ' '.join(error.messages))
        else:
            return redirect('cuentas:academico')
    return render(request, 'cuentas/formulario.html', {'form': form, 'titulo': 'Editar código y estado del curso', 'boton': 'Guardar curso'})


@personal_requerido
@require_http_methods(['GET', 'POST'])
def unidad_editar(request, pk):
    exigir(request, ('ADMIN',))
    unidad = get_object_or_404(unidades_para(request.user), pk=pk)
    form = UnidadEdicionForm(request.POST if request.method == 'POST' else None, instance=unidad)
    if request.method == 'POST' and form.is_valid():
        form.save()
        return redirect('cuentas:academico')
    return render(request, 'cuentas/formulario.html', {'form': form, 'titulo': 'Actualizar datos institucionales', 'boton': 'Guardar unidad'})


@personal_requerido
@require_http_methods(['GET', 'POST'])
def configurar_perfil(request, pk):
    exigir(request, ('ADMIN',))
    cuenta = get_object_or_404(get_user_model(), pk=pk)
    form = PerfilForm(request.POST if request.method == 'POST' else None, initial={'rol': perfil(cuenta), 'unidad': cuenta.unidad_id, 'alumno': cuenta.alumno_id})
    if request.method == 'POST' and form.is_valid():
        datos = form.cleaned_data
        try:
            with transaction.atomic():
                from historial.models import UnidadEducativa
                ids = {i for i in (cuenta.unidad_id, datos['unidad'].pk if datos['unidad'] else None) if i}
                list(UnidadEducativa.objects.select_for_update().filter(pk__in=ids).order_by('pk'))
                cuenta = get_user_model().objects.select_for_update().get(pk=pk)
                if cuenta.perfil == 'DIRECTOR' and (datos['rol'] != 'DIRECTOR' or cuenta.unidad_id != datos['unidad'].pk):
                    validar_director(cuenta)
                cuenta.perfil = datos['rol']
                cuenta.unidad = datos['unidad'] if datos['rol'] != 'ADMIN' else None
                cuenta.alumno = datos['alumno'] if datos['rol'] == 'ESTUDIANTE' else None
                cuenta.is_staff = datos['rol'] == 'ADMIN'
                cuenta.is_superuser = datos['rol'] == 'ADMIN'
                if not cuenta.codigo and cuenta.unidad:
                    cuenta.codigo = cuenta.alumno.codigo if cuenta.alumno else f'{cuenta.unidad.codigo}-{cuenta.perfil[:3]}{cuenta.pk}'
                if cuenta.perfil == 'ESTUDIANTE' and not cuenta.alumno.registros.exists():
                    if not datos['curso']:
                        raise ValidationError('Selecciona el curso para la inscripción inicial.')
                    curso = datos['curso']
                    RegistroAnual.objects.create(alumno=cuenta.alumno, gestion=curso.gestion.anio, grado=curso.curso.grado, paralelo=curso.curso.paralelo, situacion='NUEVO', archivo_origen='Vinculación de cuenta')
                cuenta.full_clean()
                cuenta.save()
                from .services import permisos_rol
                if cuenta.perfil != 'ADMIN':
                    cuenta.groups.add(permisos_rol(cuenta.perfil))
                if cuenta.perfil == 'DOCENTE':
                    AsignacionDocente.objects.update_or_create(docente=cuenta, curso=datos['curso'], defaults={'activa': True})
                if cuenta.perfil == 'DIRECTOR':
                    cuenta.unidad.operativa = True
                    cuenta.unidad.save(update_fields=['operativa'])
        except ValidationError as error:
            form.add_error(None, ' '.join(error.messages))
        else:
            return redirect('cuentas:cuentas')
    return render(request, 'cuentas/formulario.html', {'form': form, 'titulo': 'Configurar perfil y ámbito de la cuenta', 'boton': 'Guardar perfil'})


@personal_requerido
@require_http_methods(['GET', 'POST'])
def cambiar_curso(request):
    exigir(request, ('ADMIN', 'DIRECTOR'))
    form = CambioCursoForm(request.POST if request.method == 'POST' else None, usuario=request.user)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            from historial.models import MovimientoInscripcion, UnidadEducativa
            registro = form.cleaned_data['registro']
            UnidadEducativa.objects.select_for_update().get(pk=registro.alumno.colegio_id)
            registro = RegistroAnual.objects.select_for_update().get(pk=registro.pk)
            destino = form.cleaned_data['curso']
            if registro.curso_unidad_id != destino.pk:
                MovimientoInscripcion.objects.create(registro=registro, origen=registro.curso_unidad, destino=destino, autor=request.user)
                registro.grado, registro.paralelo = destino.curso.grado, destino.curso.paralelo
                registro.curso_unidad = destino
                registro.situacion = 'TRASLADO'
                registro.save()
        return redirect('cuentas:academico')
    return render(request, 'cuentas/formulario.html', {'form': form, 'titulo': 'Cambiar inscripción de curso', 'ayuda': 'La identidad, cuenta y calificaciones se conservan. El movimiento se registra en el historial.', 'boton': 'Confirmar cambio de curso'})
