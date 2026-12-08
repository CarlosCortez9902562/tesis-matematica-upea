"""Entorno local de demostración con una base SQLite propia."""

import os

os.environ.setdefault("DJANGO_SECRET_KEY", "entorno-local-ficticio-matematica-2026")
for variable in ("DB_NAME", "DB_USER", "DB_PASSWORD", "DB_HOST", "DB_PORT"):
    os.environ.setdefault(variable, "")

from .settings import *  # noqa: F403, E402

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "demo.sqlite3",  # noqa: F405
    },
}
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "testserver"]
LANGUAGE_CODE = "es"
TIME_ZONE = "America/La_Paz"
MODO_DEMOSTRACION = True
