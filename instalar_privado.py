"""Desbloquea el paquete privado localmente, sin sobreescribir datos previos."""

import getpass
import os
import secrets
import sqlite3
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEST = ROOT / "privado"
BD = "escolar.sqlite3"


def extraer(archivo, clave):
    import pyzipper

    with tempfile.TemporaryDirectory(dir=ROOT) as folder:
        temp = Path(folder)
        with pyzipper.AESZipFile(archivo) as z:
            z.setpassword(clave)
            for name in [
                BD,
                "resumen.csv",
                "revision.csv",
                "evaluacion.json",
                "control_filas.csv",
                "segunda_carga.csv",
            ]:
                (temp / name).write_bytes(z.read("privado/" + name))
        with sqlite3.connect(temp / BD) as c:
            if c.execute("pragma integrity_check").fetchone() != ("ok",):
                raise ValueError("Archivo dañado")
        c.close()
        DEST.mkdir(exist_ok=True)
        if any((DEST / p.name).exists() for p in temp.iterdir()):
            raise SystemExit("Ya hay archivos privados. Usa una copia nueva de Aula.")
        for p in sorted(temp.iterdir(), key=lambda p: p.name == BD):
            p.rename(DEST / p.name)


if __name__ == "__main__":
    if not (DEST / BD).is_file():
        paquete = ROOT / "Base_escolar_privada.zip"
        if not paquete.exists():
            raise SystemExit(
                "Copia Base_escolar_privada.zip junto a manage.py sin extraerla."
            )
        try:
            extraer(
                paquete,
                getpass.getpass(
                    "Clave del paquete privado (no se muestra al escribir): "
                )
                .strip()
                .encode(),
            )
        except Exception as e:
            raise SystemExit("Revisa la clave y el archivo privado.") from e
    if not (DEST / "clave.txt").exists():
        with (DEST / "clave.txt").open("x", encoding="ascii") as f:
            f.write(secrets.token_urlsafe(64))
    os.environ["DJANGO_SETTINGS_MODULE"] = "config.privada"
    import django

    django.setup()
    from django.core.management import call_command
    from cuentas.models import Usuario

    call_command("migrate", interactive=False)
    if not Usuario.objects.filter(is_superuser=True, is_active=True).exists():
        print(
            "Crea tu cuenta de administrador local. Guarda la contraseña en un lugar seguro."
        )
        call_command("createsuperuser")
        if not Usuario.objects.filter(is_superuser=True, is_active=True).exists():
            raise SystemExit("Vuelve a iniciar para crear el administrador.")
