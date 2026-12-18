import json
from django.conf import settings
from django.core.management.base import BaseCommand
from historial.models import RegistroAnual, UnidadEducativa
from aula.models import Version
from aula.ordinal import huella


class Command(BaseCommand):
    def add_arguments(self, p):
        p.add_argument("codigo")
        p.add_argument("--registrar-verificado", action="store_true")

    def handle(self, codigo, registrar_verificado, **kw):
        from aula.ajustar import paquete, evaluar

        u = UnidadEducativa.objects.get(codigo=codigo, es_demostracion=False)
        rows = [
            dict(
                gestion=r.gestion,
                grupo=str(r.grado) + r.paralelo,
                codigo=r.alumno.codigo,
                t1=r.t1,
                t2=r.t2,
                t3=r.t3,
                anual=r.anual,
            )
            for r in RegistroAnual.objects.filter(
                alumno__colegio=u,
                grado__in=[4, 5],
                paralelo__in=["A", "B"],
                gestion__range=(2024, 2026),
            )
            .exclude(situacion="RETIRADO")
            .select_related("alumno")
        ]
        folder = settings.BASE_DIR / "privado"
        folder.mkdir(exist_ok=True)
        m = paquete(rows, u.codigo, 2026)
        if not registrar_verificado:
            m["exploracion_2025"] = {
                f"{k}-{obj}": evaluar(rows, obj, k, 2025)
                for k in [1, 2]
                for obj in ("t3", "anual")
            }
        (folder / "evaluacion.json").write_text(
            json.dumps(m, indent=2, allow_nan=False), encoding="utf8"
        )
        if registrar_verificado:
            Version.objects.get_or_create(
                unidad=u, huella=huella(m), defaults={"datos": m}
            )
        self.stdout.write("Evaluación en privado/evaluacion.json")
