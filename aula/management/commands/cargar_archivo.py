"""Importación local, replicable y conservadora de archivos históricos."""

import csv, hashlib, unicodedata
from collections import defaultdict, Counter
from difflib import SequenceMatcher
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from django.conf import settings
from django.db import transaction
from openpyxl import load_workbook
from academico.importacion_matematica import _procesar_xlsx
from academico.models import GestionAcademica
from historial.models import Alumno, UnidadEducativa, RegistroAnual
from cuentas.models import Usuario
from historial.models import CursoUnidad
from academico.models import Curso
from aula.models import Fuente
from aula.ordinal import clase, NIVELES, nota
from aula.cotejo import Cotejo


def normal(s):
    return " ".join(
        "".join(
            c
            for c in unicodedata.normalize("NFD", str(s).upper())
            if not unicodedata.combining(c)
        ).split()
    )


def dudosos(filas, alias):
    cuenta = Counter((r["anio"], r["id"]) for r in filas)
    dudas = {k for (_, k), n in cuenta.items() if n > 1}
    claves = sorted({r["id"] for r in filas} | set(alias))
    for i, a in enumerate(claves):
        if len(a.split()) < 3 or len(alias[a]) > 1:
            dudas.add(a)
        for b in claves[i + 1 :]:
            if alias[a] and alias[b] and alias[a] == alias[b]:
                continue
            if (
                abs(len(a) - len(b)) <= 5
                and SequenceMatcher(None, a, b).ratio() >= 0.92
                or sorted(a.split()) == sorted(b.split())
            ):
                dudas.update([a, b])
    return dudas


def extraer(p, autorizar_adicionales=False):
    raw = []

    def leer(meta, datos, periodos, res):
        if meta["grado"] in [4, 5] and meta["paralelo"] in ("A", "B"):
            raw.extend((meta, *fila) for fila in datos)

    with p.open("rb") as f:
        r = _procesar_xlsx(f, {}, leer)
    if any("Falta la columna" not in e[2] for e in r["incidencias"]):
        raise CommandError("Verifica encabezados en " + p.name)
    if not raw:
        return []
    libro = load_workbook(p, read_only=True, data_only=True)
    hoja = raw[0][1]
    filas = list(libro[hoja].values)
    lista = Counter(
        normal(row[1]) for row in libro["FILIACION"].values if len(row) > 1 and row[1]
    )
    cotejo = Cotejo(libro, raw[0][0]["gestion"], hoja)
    libro.close()
    salida = []
    for m, h, i, cod, notas in raw:
        a = filas[i - 1]
        nombre = str(a[1]).strip()
        key = normal(nombre)
        boletin = h == "BOLETIN"
        errores = []
        datos = {}
        for k, j in zip(
            ("t1", "t2", "t3", "anual"),
            (11, 15, 19, 22) if boletin else (11, 14, 17, 19),
        ):
            x = a[j]
            if type(x) not in (int, float) or not 0 <= x <= 100:
                errores.append(k + " ausente o inválida")
                continue
            if k != "anual":
                x, avisos = cotejo.periodo(i, a, k, j)
                errores.extend(avisos)
                if x is None or (not autorizar_adicionales and any("ajuste adicional" in av for av in avisos)):
                    continue
            if k == "anual" and (
                len(datos) != 3 or abs(sum(datos.values()) / 3 - x) > 0.50001
            ):
                errores.append("anual sin corroborar")
                continue
            datos[k] = nota(x)
        salida.append(
            dict(
                anio=m["gestion"],
                grado=m["grado"],
                paralelo=m["paralelo"],
                nombre=nombre,
                id=key,
                matricula=lista[key] == 1,
                fila=i,
                codigo=cod,
                datos=datos,
                estado=str(a[27 if boletin else 23] or ""),
                errores=errores,
            )
        )
    return salida


class Command(BaseCommand):
    def add_arguments(self, p):
        p.add_argument("libros", type=Path)
        p.add_argument("catalogos", type=Path)
        p.add_argument("--aplicar", action="store_true")
        p.add_argument("--autorizar-adicionales", action="store_true", help="Solo tras confirmar los adicionales con la institución.")

    @transaction.atomic
    def handle(self, libros, catalogos, aplicar, autorizar_adicionales=False, **kw):
        if settings.SETTINGS_MODULE != "config.privada":
            raise CommandError("Se requiere una base privada.")
        alias = defaultdict(set)
        for p in catalogos.glob("Catalogo*.xlsx"):
            w = load_workbook(p, read_only=True, data_only=True)
            for cod, n, *_ in w.active.iter_rows(min_row=2, values_only=True):
                if cod and n:
                    alias[normal(n)].add(str(cod).upper())
            w.close()
        todo = []
        vistos = set()
        for p in sorted(libros.glob("*.xlsx")):
            digest = hashlib.sha256(p.read_bytes()).hexdigest()
            if digest in vistos:
                continue
            vistos.add(digest)
            for r in extraer(p, autorizar_adicionales):
                r.update(archivo=p.name, digest=digest)
                if r["codigo"]:
                    alias[r["id"]].add(r["codigo"])
                todo.append(r)
        if not todo:
            raise CommandError("Sin registros.")
        u, _ = UnidadEducativa.objects.get_or_create(
            codigo="NSDLP", defaults=dict(nombre="Nuestra Señora de La Paz II")
        )
        for usuario in Usuario.objects.filter(unidad=u, perfil="ESTUDIANTE"):
            alias[normal(usuario.first_name)].add(usuario.alumno.codigo)
        dudas = dudosos(todo, alias)
        codigos = Counter(next(iter(x)) for x in alias.values() if len(x) == 1)
        conteos = defaultdict(Counter)
        auditoria = []
        for r in sorted(
            todo, key=lambda x: (x["anio"], x["grado"], x["paralelo"], x["fila"])
        ):
            k, y, g, l = r["id"], r["anio"], r["grado"], r["paralelo"]
            cuenta = conteos[f"{y}-{g}{l}"]
            cuenta["filas"] += 1
            cod = next(iter(alias[k]), "")
            if k in dudas or not r["matricula"] or (cod and codigos[cod] > 1):
                cuenta["pendientes"] += 1
                auditoria.append([y, g, l, r["fila"], "Verificar identidad"])
                continue
            if not cod:
                import uuid

                cod = "LP-" + uuid.uuid4().hex[:12].upper()
                alias[k].add(cod)
            a, _ = Alumno.objects.get_or_create(colegio=u, codigo=cod)
            usuario, nuevo = Usuario.objects.get_or_create(
                alumno=a,
                defaults=dict(
                    username="nsdlp-" + cod.lower(),
                    codigo=cod,
                    perfil="ESTUDIANTE",
                    unidad=u,
                    first_name=r["nombre"],
                    cambiar_clave=True,
                ),
            )
            if nuevo:
                usuario.set_unusable_password()
                usuario.save()
            cuenta["creadas" if nuevo else "reutilizadas"] += 1
            reg, alta = RegistroAnual.objects.get_or_create(
                alumno=a,
                gestion=y,
                defaults=dict(
                    grado=g,
                    paralelo=l,
                    situacion="RETIRADO"
                    if "RETIR" in r["estado"].upper()
                    else "CONTINUA",
                    archivo_origen=r["archivo"],
                    **r["datos"],
                ),
            )
            if alta:
                Fuente.objects.create(
                    registro=reg,
                    archivo=r["archivo"],
                    huella=r["digest"],
                    fila=r["fila"],
                    estado=r["estado"],
                    nombre=r["nombre"],
                    incidencias=r["errores"],
                )
            elif not Fuente.objects.filter(
                registro=reg, huella=r["digest"], fila=r["fila"]
            ).exists():
                raise CommandError(
                    "Fuente modificada o inscripción previa. Revisar antes de actualizar."
                )
            for campo in r["datos"]:
                cuenta[campo] += 1
            auditoria.extend([y, g, l, r["fila"], e] for e in r["errores"])
        GestionAcademica.objects.filter(anio__in=[2024, 2025, 2026]).update(
            estado="CERRADA"
        )
        futura, _ = GestionAcademica.objects.get_or_create(anio=2027)
        for grado in [4, 5]:
            for paralelo in ["A", "B"]:
                curso, _ = Curso.objects.get_or_create(grado=grado, paralelo=paralelo)
                CursoUnidad.objects.get_or_create(
                    unidad=u,
                    gestion=futura,
                    curso=curso,
                    defaults={"codigo": f"{u.codigo}{grado}{paralelo}"},
                )
        if not aplicar:
            transaction.set_rollback(True)
        for name, rows in [
            (
                "revision",
                [["Gestion", "Grado", "Paralelo", "Fila Excel", "Motivo"], *auditoria],
            ),
            ("resumen", []),
        ]:
            if name == "resumen":
                campos = "filas creadas reutilizadas pendientes t1 t2 t3 anual".split()
                rows = [["Grupo", *campos]] + [
                    [k, *[q[t] for t in campos]] for k, q in conteos.items()
                ]
                self.stdout.write(str(rows))
            with (settings.BASE_DIR / "privado" / f"{name}.csv").open(
                "w", encoding="utf-8-sig", newline=""
            ) as f:
                csv.writer(f, delimiter=";").writerows(rows)
