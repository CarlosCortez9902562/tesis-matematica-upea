import json
import os
import secrets
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from aula.models import Actividad, Evidencia, Version
from aula.ordinal import huella
from aula.servicios import activar
from cuentas.models import Usuario
from historial.models import Alumno, AsignacionDocente, RegistroAnual, UnidadEducativa


class Command(BaseCommand):
    @transaction.atomic
    def handle(self, **kw):
        if (
            settings.SETTINGS_MODULE not in ("config.aula_demo", "config.aula_test", "config.render_demo")
            or settings.DATABASES["default"]["ENGINE"] != "django.db.backends.sqlite3"
        ):
            raise CommandError("Solo SQLite de demostración.")
        modelo = json.loads((Path(settings.BASE_DIR) / "aula" / "modelo_mediana_2027.json").read_text(encoding="utf8"))
        existente = UnidadEducativa.objects.filter(codigo="MUESTRA", es_demostracion=True).first()
        if existente:
            v, nueva = Version.objects.get_or_create(unidad=existente, huella=huella(modelo), defaults={"datos": modelo})
            if nueva and Version.objects.filter(unidad=existente, activa=True).exists():
                admin = Usuario.objects.filter(unidad=existente, perfil="ADMIN", is_active=True).first()
                if admin:
                    activar(v, admin)
            self.stdout.write("Se conservan los datos y versiones anteriores de tu demostración.")
            return
        if Usuario.objects.exists() or UnidadEducativa.objects.exists():
            raise CommandError("Usa una base nueva para la demostración.")
        u = UnidadEducativa.objects.create(
            codigo="MUESTRA",
            nombre="Colegio Horizonte · Ficticio",
            es_demostracion=True,
        )

        def cuenta(nombre, rol, alumno=None):
            password = "Practica-26!"
            if settings.SETTINGS_MODULE == "config.render_demo":
                password = {
                    "docente": os.environ["DEMO_DOCENTE_PASSWORD"],
                    "estudiante": os.environ["DEMO_ESTUDIANTE_PASSWORD"],
                    "admin": os.environ.get("DEMO_ADMIN_PASSWORD") or secrets.token_urlsafe(32),
                }.get(nombre, secrets.token_urlsafe(32))
            return Usuario.objects.create_user(
                nombre, password=password, perfil=rol, unidad=u, alumno=alumno
            )

        admin = cuenta("admin", "ADMIN")
        doc = cuenta("docente", "DOCENTE")
        for grado, letra in [(4, "A"), (5, "B")]:
            for i, x in enumerate([45, 66, 72, 88, 59, 80, 94, None], 1):
                a = Alumno.objects.create(
                    colegio=u, codigo=f"DEMO-{grado}{letra}-{i:02}"
                )
                r = RegistroAnual.objects.create(
                    alumno=a,
                    gestion=2027,
                    grado=grado,
                    paralelo=letra,
                    t1=x,
                    t2=(x + 2 if i in [2, 3, 4, 5] else None),
                    t3=(x - 4 if i in [2, 4] else None),
                    anual=(x - 1 if i in [2, 4] else None),
                    situacion="CONTINUA",
                    archivo_origen="Ficticio",
                )
                if i == 1:
                    AsignacionDocente.objects.create(curso=r.curso_unidad, docente=doc)
                alumno = cuenta(
                    "estudiante" if grado == 4 and i == 1 else f"alumno{grado}{i}",
                    "ESTUDIANTE",
                    a,
                )
                from aula.models import Avance, Puntaje
                from historial.contenidos import CONTENIDOS

                alumno.first_name = [
                    "Luz Valle",
                    "Río Cruz",
                    "Ada Prado",
                    "Sol Luna",
                    "Leo Monte",
                    "Teo Vidal",
                    "Mía Vega",
                    "Noa Paz",
                ][i - 1] + (" Flores" if grado == 5 else " Ríos")
                alumno.save()
                for j, unidad in enumerate(CONTENIDOS[grado][:2]):
                    fecha = "2027-03-" + str(12 + j * 8)
                    if i == 1:
                        Avance.objects.create(
                            curso=r.curso_unidad,
                            tema=unidad[2],
                            docente=doc,
                            fecha=fecha,
                        )
                    if i < 8:
                        valor = [7, 12, 16, 20, 10, 14, 19][i - 1] - j * (i % 4)
                        ev = Evidencia.objects.create(
                            registro=r,
                            docente=doc,
                            tema=unidad[2],
                            detalle=f"Práctica guiada · {valor} de 20 puntos.",
                        )
                        Puntaje.objects.create(
                            evidencia=ev,
                            trimestre=1,
                            fecha=fecha,
                            obtenido=valor,
                            maximo=20,
                        )
                if grado == 4 and i == 1:
                    e = Evidencia.objects.create(
                        registro=r,
                        docente=doc,
                        tema="Ecuaciones de primer grado",
                        detalle="Al despejar x cambió el signo en un solo miembro. Ejemplo ficticio.",
                    )
                    Actividad.objects.create(
                        registro=r,
                        docente=doc,
                        evidencia=e,
                        tema=e.tema,
                        decision="Practicar la misma operación a ambos lados.",
                        ejercicio="1. Resuelve 3x + 5 = 20.\n2. Resuelve 2x − 7 = 9.\nExplica tus pasos y comprueba cada resultado.",
                    )
        m = modelo
        activar(Version.objects.create(unidad=u, huella=huella(m), datos=m), admin)
        self.stdout.write("Dos cursos ficticios preparados.")
