"""Configuración de pruebas aislada de .env y PostgreSQL."""

from unittest.mock import patch

with patch("dotenv.load_dotenv"), patch.dict(
    "os.environ",
    {
        "DJANGO_SECRET_KEY": "clave-ficticia-de-pruebas",
        "DB_NAME": "",
        "DB_USER": "",
        "DB_PASSWORD": "",
        "DB_HOST": "",
        "DB_PORT": "",
    },
):
    from .settings import *  # noqa: F403


DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
