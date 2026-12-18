"""Base local de trabajo, aislada de la demostración."""

from .aula_demo import *
from django.core.exceptions import ImproperlyConfigured

DEBUG = False
carpeta = BASE_DIR / "privado"
if not (carpeta / "clave.txt").exists():
    raise ImproperlyConfigured(
        "Ejecuta INICIAR_PRIVADO.bat para preparar la clave local."
    )
SECRET_KEY = (carpeta / "clave.txt").read_text().strip()
DATABASES["default"]["NAME"] = carpeta / "escolar.sqlite3"
SESSION_COOKIE_NAME="aula_privada_sesion"
CSRF_COOKIE_NAME="aula_privada_csrf"
SESSION_EXPIRE_AT_BROWSER_CLOSE=True
