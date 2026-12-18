from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from academico.demo_matematica import preparar_inscripciones_demo


class Command(BaseCommand):
    help = "Prepara doce inscripciones ficticias de 4.º A, gestión 2026, sin cargar notas."

    def handle(self, *args, **options):
        if not getattr(settings, "MODO_DEMOSTRACION", False):
            raise CommandError("Utiliza --settings=config.demo_settings para la demostración.")
        try:
            creadas = preparar_inscripciones_demo()
        except ValidationError as error:
            raise CommandError(" ".join(error.messages)) from error
        self.stdout.write(self.style.SUCCESS(
            f"4.º A ficticio preparado. Inscripciones nuevas: {creadas}. "
            "Descarga y carga el ejemplo desde /demostracion/cargar/."
        ))
