from django.db import transaction
from django.utils import timezone

from historial.models import RegistroAnual, UnidadEducativa

from .models import Cambio, Pronostico, Version
from .ordinal import NIVELES, nota, probabilidades, valido, decidir


def vigente(r):
    v = Version.objects.filter(unidad=r.alumno.colegio, activa=True).first()
    if (
        v
        and valido(v)
        and (v.unidad.es_demostracion or not v.datos.get("evaluacion_exploratoria"))
        and r.gestion > v.datos["prueba"]
        and r.grado in (4, 5)
        and r.paralelo in ("A", "B")
    ):
        return v


def estimar(r):
    if r.t1 is None or r.situacion == "RETIRADO":
        return
    v = vigente(r)
    if v:
        from .horizontes import generar

        generar(r, v)
        if r.t2 is not None:
            return
        p = probabilidades(v.datos, r.t1)
        return Pronostico.objects.get_or_create(
            registro=r,
            version=v,
            t1=r.t1,
            defaults={"probabilidades": p, "nivel": NIVELES[decidir(p, v.datos.get("decision", "argmax"))]},
        )[0]


@transaction.atomic
def activar(v, usuario, habilitar=True):
    UnidadEducativa.objects.select_for_update().get(pk=v.unidad_id)
    v = Version.objects.select_for_update().get(pk=v.pk)
    if habilitar and not v.unidad.es_demostracion and v.datos.get("evaluacion_exploratoria"):
        raise ValueError("Evaluación exploratoria: requiere validación independiente antes de habilitar.")
    if habilitar and not valido(v):
        raise ValueError(
            "El modelo no corresponde a esta unidad o no supera los controles."
        )
    if habilitar:
        Version.objects.filter(unidad=v.unidad, activa=True).update(
            activa=False, responsable=usuario, cambiada=timezone.now()
        )
    v.activa = habilitar
    v.responsable = usuario
    v.save()
    if habilitar:
        for r in RegistroAnual.objects.select_for_update().filter(
            alumno__colegio=v.unidad,
            t1__isnull=False,
            gestion__gt=v.datos["prueba"],
        ):
            estimar(r)


def par(r):
    return [nota(n) if n is not None else None for n in (r.t1, r.t2)]


def cambiar(r, t1, t2, autor, motivo, lote=None, t3=None, anual=None):
    antes = par(r)
    despues = [nota(t1), nota(t2) if t2 is not None else antes[1]]
    if t3 is not None or anual is not None:
        if despues[1] is None or (anual is not None and t3 is None and r.t3 is None):
            raise ValueError("Faltan notas de trimestres anteriores.")
        antes += [nota(n) if n is not None else None for n in [r.t3, r.anual]]
        despues += [
            nota(n) if n is not None else a for n, a in zip([t3, anual], antes[2:])
        ]
    if antes == despues:
        return
    if r.curso_unidad.gestion.estado != "ABIERTA":
        raise ValueError("La gestión está cerrada.")
    if (
        any(x is not None and x != y for x, y in zip(antes, despues))
        and not motivo.strip()
    ):
        raise ValueError("Indica el motivo de la corrección.")
    r.t1, r.t2 = despues[:2]
    if len(despues) > 2:
        r.t3, r.anual = despues[2:]
    r.save(update_fields=["t1", "t2", "t3", "anual", "actualizado"])
    Cambio.objects.create(
        registro=r,
        autor=autor,
        lote=lote,
        antes=antes,
        despues=despues,
        motivo=motivo.strip() or "Registro inicial",
    )
    estimar(r)
