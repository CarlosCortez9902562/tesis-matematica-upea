from .acceso import perfil


def panel(request):
    rol = perfil(request.user) if request.user.is_authenticated else ''
    return {'rol_actual': rol, 'es_administrador': rol == 'ADMIN',
            'es_director': rol == 'DIRECTOR', 'es_docente': rol == 'DOCENTE',
            'es_estudiante': rol == 'ESTUDIANTE'}
