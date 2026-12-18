import csv
from collections import Counter, defaultdict
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from academico.correspondencias import clasificar_correspondencias


PERIODOS = ("T1", "T2", "T3")
CABECERA = ("Gestión", "Grado", "Paralelo", "Código interno", *PERIODOS)
CONTEOS = ("incluidas", "pendientes", "conflicto", "notas_faltantes", "otras_invalidas")


class Command(BaseCommand):
    help = "Cuenta casos exportables de Matemática y escribe el CSV solo si se indica --salida."
    requires_system_checks = []

    def add_arguments(self, parser):
        parser.add_argument("tablas", nargs="+", type=Path, help="Tablas de correspondencias CSV.")
        parser.add_argument("--modo", choices=("trimestral", "anual"), default="trimestral")
        parser.add_argument("--salida", type=Path, help="Ruta de un CSV nuevo, sin sobrescribir.")

    def handle(self, *args, **options):
        try:
            anual = options["modo"] == "anual"
            periodos = ("T1", "Anual") if anual else PERIODOS
            grupos, listas = clasificar_correspondencias(options["tablas"], anual=anual)
            gestiones = defaultdict(Counter)
            for (gestion, _, _), conteo in grupos.items():
                resumen = gestiones[gestion]
                pendientes = conteo["pendientes"]
                conflictos = conteo["verificadas_con_conflicto"]
                resumen["pendientes"] += pendientes
                resumen["conflicto"] += conflictos
                resumen["otras_invalidas"] += conteo["total"] - pendientes - conflictos - conteo["listas"]
                if anual:
                    resumen["sin_etiqueta"] += conteo["sin_etiqueta"]

            filas = []
            for grupo, codigo, notas in listas:
                resumen = gestiones[grupo[0]]
                if all(p in notas and (not anual or 0 <= notas[p] <= 100) for p in periodos):
                    filas.append((*grupo, codigo, *(notas[p] for p in periodos)))
                    resumen["incluidas"] += 1
                else:
                    resumen["notas_faltantes"] += 1

            if options["salida"] is not None:
                with options["salida"].open("x", encoding="utf-8-sig", newline="") as salida:
                    escritor = csv.writer(salida)
                    escritor.writerow((*CABECERA[:4], *periodos))
                    escritor.writerows(sorted(filas))
        except (OSError, ValueError, csv.Error) as error:
            raise CommandError(str(error)) from error

        columnas = (*CONTEOS, "sin_etiqueta") if anual else CONTEOS
        self.stdout.write("gestion;" + ";".join(columnas))
        for gestion, resumen in sorted(gestiones.items()):
            self.stdout.write(";".join((gestion, *(str(resumen[campo]) for campo in columnas))))
        self.stdout.write(f"{len(filas)} casos exportables.")
