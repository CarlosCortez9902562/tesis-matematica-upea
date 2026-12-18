import hashlib
import secrets
import string
from unicodedata import normalize

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.views.decorators.debug import sensitive_variables

from academico.models import Curso, GestionAcademica
from historial.models import Alumno, AsignacionDocente, CursoUnidad, RegistroAnual, UnidadEducativa
from .acceso import cursos_para, perfil, unidades_para
from .models import CorrelativoCuenta
from .transacciones import reintentar_escritura


def permisos_rol(rol):
    if rol == 'ESTUDIANTE':
        codigos = ('view_registroanual', 'view_evaluacioncontenido')
    else:
        codigos = ('view_registroanual', 'add_registroanual', 'change_registroanual', 'add_alumno',
                   'view_documento', 'add_documento', 'view_intervencion', 'add_intervencion',
                   'add_evaluacioncontenido', 'change_evaluacioncontenido',
                   'add_autoevaluacion', 'change_autoevaluacion', 'add_contextoestudio', 'change_contextoestudio')
    grupo, creado = Group.objects.get_or_create(name=f'Perfil {rol.title()}')
    if creado:
        grupo.permissions.set(Permission.objects.filter(content_type__app_label='historial', codename__in=codigos))
    return grupo


def clave_temporal():
    return ''.join(secrets.choice(string.ascii_lowercase) for _ in range(20))


def prefijo(unidad):
    return ''.join(c for c in unidad.codigo.upper() if c.isalnum())[:12] or f'UE{unidad.pk}'


def validar_ambito(actor, unidad):
    if perfil(actor) not in ('ADMIN', 'DIRECTOR', 'DOCENTE') or not unidades_para(actor).filter(pk=unidad.pk).exists():
        raise PermissionDenied


def vincular_registro(registro):
    gestion, _ = GestionAcademica.objects.get_or_create(anio=registro.gestion)
    curso, _ = Curso.objects.get_or_create(grado=registro.grado, paralelo=registro.paralelo)
    oferta, _ = CursoUnidad.objects.get_or_create(
        unidad=registro.alumno.colegio, gestion=gestion, curso=curso,
        defaults={'codigo': f'{prefijo(registro.alumno.colegio)}{registro.grado}{registro.paralelo}'},
    )
    registro.curso_unidad = oferta


@sensitive_variables()
def nueva_cuenta(unidad, rol, codigo=None, alumno=None, nombres=''):
    """Se invoca dentro del bloqueo transaccional de la unidad."""
    Usuario = get_user_model()
    if alumno:
        existente = Usuario.objects.filter(alumno=alumno).first()
        if existente:
            return existente, None
    secuencia, _ = CorrelativoCuenta.objects.get_or_create(unidad=unidad, perfil=rol)
    marca = {'DIRECTOR': 'DIR', 'DOCENTE': 'DOC', 'ESTUDIANTE': 'EST'}[rol]
    while True:
        secuencia.ultimo += 1
        n = secuencia.ultimo
        propuesto = codigo or f'{prefijo(unidad)}-{marca}{n:02d}'
        if rol == 'DIRECTOR' and not codigo:
            propuesto = f'{prefijo(unidad)}-DIR{unidad.anio_creacion or ""}{n:02d}'
        if Usuario.objects.filter(unidad=unidad, codigo=propuesto).exists():
            if codigo:
                raise ValidationError('El código ya pertenece a otra cuenta de esta unidad.')
            continue
        login_unidad = ''.join(c for c in normalize('NFKD', prefijo(unidad)) if c.isascii() and c.isalnum()).lower()
        base = f'{login_unidad}{unidad.anio_creacion or ""}{marca.lower()}{n:02d}'
        huella = hashlib.sha256(unidad.codigo.encode()).hexdigest()[:10]
        username = f'{base}{huella}'
        if Usuario.objects.filter(username__iexact=username).exists():
            continue
        clave = clave_temporal()
        try:
            with transaction.atomic():
                cuenta = Usuario.objects.create_user(
                    username=username, password=clave, codigo=propuesto, perfil=rol, unidad=unidad,
                    alumno=alumno, first_name=nombres.strip(), cambiar_clave=True,
                )
        except IntegrityError:
            if alumno:
                existente = Usuario.objects.filter(alumno=alumno).first()
                if existente:
                    return existente, None
            continue
        break
    secuencia.save(update_fields=['ultimo'])
    cuenta.groups.add(permisos_rol(rol))
    return cuenta, {'codigo': cuenta.codigo, 'usuario': cuenta.username, 'clave': clave, 'perfil': cuenta.get_perfil_display()}


@reintentar_escritura
@transaction.atomic
@sensitive_variables()
def crear_unidad(actor, codigo, nombre, anio, director):
    if perfil(actor) != 'ADMIN':
        raise PermissionDenied
    unidad = UnidadEducativa(codigo=codigo, nombre=nombre, anio_creacion=anio)
    unidad.full_clean()
    unidad.save()
    cuenta, entrega = nueva_cuenta(unidad, 'DIRECTOR', nombres=director)
    unidad.operativa = True
    unidad.save(update_fields=['operativa'])
    return unidad, entrega


@reintentar_escritura
@transaction.atomic
def crear_curso(actor, unidad, anio, grado, paralelo, codigo=''):
    UnidadEducativa.objects.select_for_update().get(pk=unidad.pk)
    actor.refresh_from_db()
    validar_ambito(actor, unidad)
    gestion, _ = GestionAcademica.objects.get_or_create(anio=anio)
    if gestion.estado != 'ABIERTA':
        raise ValidationError('La gestión está cerrada para nuevas inscripciones y cursos.')
    curso, _ = Curso.objects.get_or_create(grado=grado, paralelo=paralelo)
    codigo_indicado = codigo.strip().upper()
    codigo = codigo_indicado or f'{prefijo(unidad)}{grado}{paralelo}'
    if CursoUnidad.objects.filter(unidad=unidad, gestion=gestion, codigo=codigo).exclude(curso=curso).exists():
        raise ValidationError('Ese código de curso ya identifica otro grado o paralelo en esta gestión.')
    oferta, nueva = CursoUnidad.objects.get_or_create(
        unidad=unidad, gestion=gestion, curso=curso,
        defaults={'codigo': codigo},
    )
    if codigo_indicado and oferta.codigo != codigo_indicado:
        raise ValidationError('El grado y paralelo ya están registrados con otro código de curso.')
    if not oferta.activo:
        raise ValidationError('El curso está retirado. Solicita su reactivación al director o administrador.')
    if perfil(actor) == 'DOCENTE':
        propia = AsignacionDocente.objects.filter(curso=oferta, docente=actor, activa=True).exists()
        if not nueva and not propia:
            raise ValidationError('El curso ya existe. Solicita al director o administrador tu asignación.')
        AsignacionDocente.objects.get_or_create(curso=oferta, docente=actor)
    return oferta


@reintentar_escritura
@transaction.atomic
@sensitive_variables()
def crear_persona(actor, unidad, rol, codigo='', nombres='', curso=None):
    UnidadEducativa.objects.select_for_update().get(pk=unidad.pk)
    actor.refresh_from_db()
    validar_ambito(actor, unidad)
    rol_actor = perfil(actor)
    if rol == 'DIRECTOR' and rol_actor != 'ADMIN':
        raise PermissionDenied
    if rol == 'DOCENTE' and rol_actor not in ('ADMIN', 'DIRECTOR'):
        raise PermissionDenied
    if rol not in ('DIRECTOR', 'DOCENTE', 'ESTUDIANTE'):
        raise PermissionDenied
    if rol in ('DOCENTE', 'ESTUDIANTE'):
        if curso is None or curso.unidad_id != unidad.pk or not cursos_para(actor).filter(pk=curso.pk).exists():
            raise ValidationError('Selecciona un curso autorizado de la misma unidad.')
        if curso.gestion.estado != 'ABIERTA':
            raise ValidationError('La gestión está cerrada para nuevas inscripciones.')
    codigo = codigo.strip().upper()
    if rol == 'ESTUDIANTE':
        if not codigo:
            secuencia, _ = CorrelativoCuenta.objects.get_or_create(unidad=unidad, perfil=rol)
            numero = secuencia.ultimo + 1
            codigo = f'{prefijo(unidad)}{curso.curso.grado}{curso.curso.paralelo}-EST{numero:02d}'
            while Alumno.objects.filter(colegio=unidad, codigo=codigo).exists():
                numero += 1
                codigo = f'{prefijo(unidad)}{curso.curso.grado}{curso.curso.paralelo}-EST{numero:02d}'
        alumno, _ = Alumno.objects.get_or_create(colegio=unidad, codigo=codigo)
        registro = RegistroAnual.objects.filter(alumno=alumno, gestion=curso.gestion.anio).first()
        if registro and (registro.grado, registro.paralelo) != (curso.curso.grado, curso.curso.paralelo):
            raise ValidationError('El estudiante ya está inscrito en otro curso de esta gestión. Conserva su identidad y solicita el cambio al director.')
        if registro is None:
            RegistroAnual.objects.create(
                alumno=alumno, gestion=curso.gestion.anio, grado=curso.curso.grado,
                paralelo=curso.curso.paralelo, situacion='NUEVO', curso_unidad=curso,
                archivo_origen='Alta académica por código',
            )
        cuenta, entrega = nueva_cuenta(unidad, rol, codigo=codigo, alumno=alumno, nombres=nombres)
    else:
        cuenta = get_user_model().objects.filter(unidad=unidad, codigo=codigo).first() if codigo else None
        if cuenta and cuenta.perfil != rol:
            raise ValidationError('El código pertenece a otro perfil.')
        entrega = None
        if cuenta is None:
            cuenta, entrega = nueva_cuenta(unidad, rol, codigo=codigo or None, nombres=nombres)
        if rol == 'DOCENTE':
            AsignacionDocente.objects.update_or_create(docente=cuenta, curso=curso, defaults={'activa': True})
    if nombres and cuenta.first_name != nombres.strip():
        cuenta.first_name = nombres.strip()
        cuenta.save(update_fields=['first_name'])
    return cuenta, entrega


def validar_retiro_docente(curso, docente=None):
    """Con la unidad bloqueada, comprueba a quién dejaría sin curso el retiro."""
    actuales = AsignacionDocente.objects.filter(
        curso=curso, activa=True, curso__activo=True, docente__perfil='DOCENTE',
        docente__is_active=True, docente__unidad=curso.unidad,
    )
    if docente is not None:
        actuales = actuales.filter(docente=docente)
    alternativas = AsignacionDocente.objects.filter(
        curso__unidad=curso.unidad, curso__activo=True, activa=True,
    ).exclude(curso=curso).values('docente_id')
    if actuales.exclude(docente_id__in=alternativas).exists():
        raise ValidationError('Antes del retiro, asigna otro curso a cada docente activo que solo tiene este curso.')


def validar_reactivacion(cuenta):
    if cuenta.perfil == 'DOCENTE' and not cuenta.asignaciones.filter(
        activa=True, curso__activo=True, curso__unidad_id=cuenta.unidad_id,
    ).exists():
        raise ValidationError('Configura primero el perfil docente con una asignación vigente para reactivar la cuenta.')


def validar_director(cuenta):
    if cuenta.perfil == 'DIRECTOR' and cuenta.is_active and cuenta.unidad_id:
        if cuenta.unidad.operativa and not get_user_model().objects.filter(
            unidad_id=cuenta.unidad_id, perfil='DIRECTOR', is_active=True,
        ).exclude(pk=cuenta.pk).exists():
            raise ValidationError('La unidad operativa debe conservar al menos un director activo.')


@reintentar_escritura
@transaction.atomic
def baja_cuenta(actor, cuenta):
    if perfil(actor) != 'ADMIN':
        raise PermissionDenied
    if cuenta.unidad_id:
        UnidadEducativa.objects.select_for_update().get(pk=cuenta.unidad_id)
    cuenta = get_user_model().objects.select_for_update().get(pk=cuenta.pk)
    validar_director(cuenta)
    cuenta.is_active = False
    cuenta.save(update_fields=['is_active'])


@reintentar_escritura
@transaction.atomic
@sensitive_variables()
def restablecer(actor, cuenta):
    if perfil(actor) != 'ADMIN':
        raise PermissionDenied
    cuenta = get_user_model().objects.select_for_update().get(pk=cuenta.pk)
    clave = clave_temporal()
    cuenta.set_password(clave)
    cuenta.cambiar_clave = True
    cuenta.save(update_fields=['password', 'cambiar_clave'])
    return {'codigo': cuenta.codigo or cuenta.username, 'usuario': cuenta.username, 'clave': clave, 'perfil': cuenta.get_perfil_display()}
