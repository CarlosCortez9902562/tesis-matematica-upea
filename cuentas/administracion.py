from django import forms
from django.contrib import messages
from django.contrib.auth.models import Group
from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Count
from django.db.models.deletion import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from historial.models import (AsignacionDocente, ContextoEstudio, Documento, EvaluacionContenido,
                             Intervencion, MovimientoInscripcion, RegistroAnual, UnidadEducativa, BajaUnidad)
from .acceso import personal_requerido, exigir
from .models import CorrelativoCuenta


class GrupoForm(forms.ModelForm):
    class Meta:
        model = Group
        fields = ('name', 'permissions')
        labels = {'name': 'Nombre del grupo', 'permissions': 'Permisos del grupo'}
        widgets = {'permissions': forms.CheckboxSelectMultiple()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['permissions'].queryset = self.fields['permissions'].queryset.select_related('content_type')


@personal_requerido
@require_http_methods(['GET', 'POST'])
def grupos(request, pk=None, accion='lista'):
    exigir(request, ('ADMIN',))
    if accion == 'lista':
        consulta = request.GET.get('q', '').strip()
        lista = Group.objects.filter(name__icontains=consulta).annotate(total=Count('permissions')).order_by('name')
        return render(request, 'cuentas/grupos.html', {'grupos': lista, 'q': consulta})
    grupo = get_object_or_404(Group, pk=pk) if pk else None
    base = grupo and grupo.name in {'Perfil Director', 'Perfil Docente', 'Perfil Estudiante'}
    if accion == 'eliminar':
        if request.method == 'POST':
            if base:
                messages.error(request, 'Este grupo asigna permisos a las nuevas cuentas del perfil.')
            else:
                grupo.delete()
                messages.success(request, 'Grupo eliminado.')
            return redirect('cuentas:grupos')
        return render(request, 'cuentas/confirmar_baja.html', {'objeto': grupo, 'tipo': 'grupo',
            'detalle': 'Las cuentas conservarán sus demás grupos y permisos.', 'bloqueado': base})
    form = GrupoForm(request.POST if request.method == 'POST' else None, instance=grupo)
    if base:
        form.fields['name'].disabled = True
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Grupo guardado.')
        return redirect('cuentas:grupos')
    seleccionados = {str(i) for i in (form['permissions'].value() or [])}
    secciones = {}
    for permiso in form.fields['permissions'].queryset:
        modelo = permiso.content_type.model_class()
        seccion = str(modelo._meta.verbose_name_plural).capitalize() if modelo else permiso.content_type.model
        accion = permiso.codename.split('_', 1)[0]
        etiqueta = {'add':'Crear', 'change':'Editar', 'delete':'Eliminar', 'view':'Consultar'}.get(accion, permiso.name)
        secciones.setdefault(seccion, []).append((permiso.pk, etiqueta, str(permiso.pk) in seleccionados))
    return render(request, 'cuentas/grupo_form.html', {'grupo':grupo, 'form':form, 'secciones':sorted(secciones.items())})


@personal_requerido
@require_http_methods(['GET', 'POST'])
def eliminar_unidad(request, pk):
    exigir(request, ('ADMIN',))
    unidad = get_object_or_404(UnidadEducativa, pk=pk)
    registros = RegistroAnual.objects.filter(alumno__colegio=unidad)
    detalle = (f'Se eliminarán {unidad.cuentas.count()} cuentas de esta unidad, {unidad.cursos.count()} cursos, '
               f'{unidad.alumnos.count()} estudiantes, {registros.count()} registros anuales con sus evaluaciones '
               f'y {unidad.documentos.count()} documentos. La eliminación es permanente.')
    if request.method == 'POST' and request.POST.get('codigo', '').strip() == unidad.codigo:
        try:
            with transaction.atomic():
                unidad = get_object_or_404(UnidadEducativa.objects.select_for_update(), pk=pk)
                if unidad.cuentas.filter(is_superuser=True).exists():
                    raise ProtectedError('Administrador vinculado', [])
                archivos = list(unidad.documentos.values_list('archivo', flat=True))
                unidad.documentos.all().delete()
                for modelo in (MovimientoInscripcion, Intervencion, ContextoEstudio, EvaluacionContenido):
                    modelo.objects.filter(registro__in=registros).delete()
                registros.delete()
                AsignacionDocente.objects.filter(curso__unidad=unidad).delete()
                unidad.cursos.all().delete()
                unidad.cuentas.all().delete()
                unidad.alumnos.all().delete()
                CorrelativoCuenta.objects.filter(unidad=unidad).delete()
                BajaUnidad.objects.get_or_create(codigo=unidad.codigo)
                unidad.delete()
                def retirar_adjuntos():
                    for nombre in archivos:
                        if nombre and not Documento.objects.filter(archivo=nombre).exists():
                            default_storage.delete(nombre)
                transaction.on_commit(retirar_adjuntos, robust=True)
        except ProtectedError:
            messages.error(request, 'Hay vínculos protegidos fuera de la unidad. Revisa sus cuentas y referencias antes de eliminarla.')
        else:
            messages.success(request, 'Unidad educativa eliminada.')
            return redirect('cuentas:academico')
    elif request.method == 'POST':
        messages.error(request, 'El código escrito debe coincidir con el código institucional.')
    return render(request, 'cuentas/confirmar_baja.html', {'tipo': 'unidad educativa', 'objeto': unidad,
                  'detalle': detalle, 'codigo': unidad.codigo})
