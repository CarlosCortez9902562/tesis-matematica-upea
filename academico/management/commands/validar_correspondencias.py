import csv
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from academico.correspondencias import CONTEOS, validar_correspondencias


class Command(BaseCommand):
    help = "Valida correspondencias XLSX en solo lectura y muestra conteos por gestión, grado y paralelo."
    requires_system_checks = []

    def add_arguments(self, parser):
        parser.add_argument("tabla", type=Path, help="CSV separado por punto y coma con las referencias a los XLSX.")

    def handle(self, *args, **options):
        try:
            grupos = validar_correspondencias(options["tabla"])
        except (OSError, ValueError, csv.Error) as error:
            raise CommandError(str(error)) from error

        self.stdout.write("gestion;grado;paralelo;" + ";".join(CONTEOS))
        for grupo, conteo in sorted(grupos.items()):
            self.stdout.write(";".join((*grupo, *(str(conteo[campo]) for campo in CONTEOS))))
