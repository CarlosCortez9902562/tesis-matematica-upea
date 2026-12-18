from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from .models import Estudiante, GestionAcademica, Inscripcion


def _cambiar_estado(*, usuario, gestion_id, nuevo_estado, permiso):
    permisos_requeridos = (
        "academico.change_gestionacademica",
        permiso,
    )

    if (
        not usuario.is_authenticated
        or not usuario.is_active
        or not usuario.has_perms(permisos_requeridos)
    ):
        raise PermissionDenied(
            "No tienes permiso para realizar esta operación."
        )

    with transaction.atomic():
        gestion = (
            GestionAcademica.objects
            .select_for_update()
            .get(pk=gestion_id)
        )

        if gestion.estado == nuevo_estado:
            return gestion, False

        gestion.estado = nuevo_estado
        gestion.save(update_fields=["estado"])

    return gestion, True


def cerrar_gestion(*, usuario, gestion_id):
    return _cambiar_estado(
        usuario=usuario,
        gestion_id=gestion_id,
        nuevo_estado=GestionAcademica.Estado.CERRADA,
        permiso="academico.cerrar_gestionacademica",
    )


def reabrir_gestion(*, usuario, gestion_id):
    return _cambiar_estado(
        usuario=usuario,
        gestion_id=gestion_id,
        nuevo_estado=GestionAcademica.Estado.ABIERTA,
        permiso="academico.reabrir_gestionacademica",
    )

def inscribir_estudiante(
    *,
    usuario,
    estudiante_id,
    gestion_id,
    curso_id,
):
    if (
        not usuario.is_authenticated
        or not usuario.is_active
        or not usuario.has_perm("academico.add_inscripcion")
    ):
        raise PermissionDenied(
            "No tienes permiso para registrar inscripciones."
        )

    with transaction.atomic():
        gestion = (
            GestionAcademica.objects
            .select_for_update()
            .get(pk=gestion_id)
        )

        if gestion.estado != GestionAcademica.Estado.ABIERTA:
            raise ValidationError({
                "gestion": (
                    "No se pueden registrar inscripciones "
                    "en una gestión cerrada."
                ),
            })

        estudiante = (
            Estudiante.objects
            .select_for_update()
            .get(pk=estudiante_id)
        )

        if not estudiante.activo:
            raise ValidationError({
                "estudiante": (
                    "No se puede inscribir a un estudiante inactivo."
                ),
            })

        if Inscripcion.objects.filter(
            estudiante=estudiante,
            gestion=gestion,
        ).exists():
            raise ValidationError({
                "estudiante": (
                    "El estudiante ya tiene una inscripción "
                    "en esta gestión."
                ),
            })

        inscripcion = Inscripcion(
            estudiante=estudiante,
            gestion=gestion,
            curso_id=curso_id,
        )
        inscripcion.save()

    return inscripcion