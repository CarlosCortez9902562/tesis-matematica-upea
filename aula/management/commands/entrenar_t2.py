import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from aula.models import Version
from aula.ordinal import huella
from historial.models import RegistroAnual, UnidadEducativa


class Command(BaseCommand):
    help = "Ajusta y registra una versión inactiva con datos institucionales revisados."

    def add_arguments(self, p):
        p.add_argument("unidad")
        p.add_argument("--prueba", required=True, type=int, choices=[2025, 2026])
        p.add_argument("--datos-verificados", action="store_true")

    def handle(self, unidad, prueba, datos_verificados, **kw):
        from aula.analisis import entrenar

        ue = UnidadEducativa.objects.filter(
            codigo=unidad, es_demostracion=False
        ).first()
        if not ue or not datos_verificados:
            raise CommandError(
                "Se requiere unidad institucional y confirmar códigos, escala, T2 y partición con --datos-verificados."
            )
        datos = (
            RegistroAnual.objects.filter(
                alumno__colegio=ue, grado__in=[4, 5], paralelo__in=["A", "B"]
            )
            .exclude(situacion="RETIRADO")
            .values_list("gestion", "alumno__codigo", "t1", "t2")
        )
        try:
            m = entrenar(datos, unidad, prueba)
        except ValueError as e:
            raise CommandError(str(e))
        d = Path(settings.BASE_DIR) / "privado"
        d.mkdir(exist_ok=True)
        (d / (m["version"] + ".json")).write_text(
            json.dumps(m, indent=2), encoding="utf8"
        )
        Version.objects.get_or_create(
            unidad=ue, huella=huella(m), defaults={"datos": m}
        )
        self.stdout.write(
            f"{m['version']} disponible para revisión del administrador. No activado."
        )
