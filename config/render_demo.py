"""Demostración web aislada; nunca usa la base institucional."""
import os

for key in ("DJANGO_SECRET_KEY", "DEMO_DOCENTE_PASSWORD", "DEMO_ESTUDIANTE_PASSWORD"):
    if not os.environ.get(key) or len(os.environ[key]) < 12:
        raise RuntimeError(f"Define {key} con al menos 12 caracteres en Render.")
if os.environ["DEMO_DOCENTE_PASSWORD"] == os.environ["DEMO_ESTUDIANTE_PASSWORD"]:
    raise RuntimeError("Usa contraseñas diferentes para cada perfil.")

from .aula_demo import *

DEBUG = False
ALLOWED_HOSTS = [os.environ["RENDER_EXTERNAL_HOSTNAME"]]
CSRF_TRUSTED_ORIGINS = ["https://" + ALLOWED_HOSTS[0]]
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_HSTS_SECONDS = 3600
MIDDLEWARE = [MIDDLEWARE[0], "whitenoise.middleware.WhiteNoiseMiddleware", *MIDDLEWARE[1:]]
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_ROOT = BASE_DIR / "demo_archivos"
