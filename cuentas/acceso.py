from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied


def perfil(usuario):
    if not usuario.is_authenticated or not usuario.is_active:
        return ''
    if usuario.is_superuser:
        return 'ADMIN'
    return usuario.perfil


def personal_requerido(vista):
    @wraps(vista)
    def comprobar(request, *args, **kwargs):
        if not request.user.is_authenticated or not request.user.is_active:
            return redirect_to_login(request.get_full_path(), '/acceso/')
        rol = perfil(request.user)
        # Compatibilidad de cuentas de personal anteriores a la asignación de perfiles.
        legado = not rol and request.user.is_staff
        if rol not in ('ADMIN', 'DIRECTOR', 'DOCENTE') and not legado:
            raise PermissionDenied
        return vista(request, *args, **kwargs)
    return comprobar


def exigir(request, roles):
    if not request.user.is_authenticated or not request.user.is_active or perfil(request.user) not in roles:
        raise PermissionDenied


def unidades_para(usuario):
    from historial.models import UnidadEducativa
    qs = UnidadEducativa.objects.all()
    rol = perfil(usuario)
    if rol == 'ADMIN':
        return qs
    if rol in ('DIRECTOR', 'DOCENTE'):
        return qs.filter(pk=usuario.unidad_id)
    if not rol and usuario.is_staff:
        return qs.filter(usuarios=usuario)
    return qs.none()


def cursos_para(usuario):
    from historial.models import CursoUnidad
    qs = CursoUnidad.objects.filter(activo=True).select_related('unidad', 'gestion', 'curso')
    rol = perfil(usuario)
    if rol == 'ADMIN':
        return qs
    if rol == 'DIRECTOR':
        return qs.filter(unidad_id=usuario.unidad_id)
    if rol == 'DOCENTE':
        return qs.filter(unidad_id=usuario.unidad_id, asignaciones__docente=usuario, asignaciones__activa=True).distinct()
    if not rol and usuario.is_staff:
        return qs.filter(unidad__in=unidades_para(usuario))
    return qs.none()


def registros_para(usuario):
    from historial.models import RegistroAnual
    qs = RegistroAnual.objects.all()
    rol = perfil(usuario)
    if rol == 'ADMIN':
        return qs
    if rol == 'DIRECTOR':
        return qs.filter(alumno__colegio_id=usuario.unidad_id)
    if rol == 'DOCENTE':
        return qs.filter(curso_unidad__in=cursos_para(usuario))
    if rol == 'ESTUDIANTE':
        return qs.filter(alumno_id=usuario.alumno_id) if usuario.alumno_id else qs.none()
    if not rol and usuario.is_staff:
        return qs.filter(alumno__colegio__in=unidades_para(usuario))
    return qs.none()


def comprobar_curso(usuario, unidad, gestion, grado, paralelo):
    if perfil(usuario) == 'ADMIN':
        return
    if not perfil(usuario) and usuario.is_staff:
        if unidades_para(usuario).filter(pk=unidad.pk).exists():
            return
    if not cursos_para(usuario).filter(unidad=unidad, gestion__anio=gestion, curso__grado=grado, curso__paralelo=paralelo).exists():
        raise PermissionDenied('El curso queda fuera de tus asignaciones.')


def documentos_para(usuario):
    from historial.models import Documento
    qs = Documento.objects.filter(colegio__in=unidades_para(usuario))
    if perfil(usuario) == 'DOCENTE':
        return qs.filter(curso__in=cursos_para(usuario))
    return qs
