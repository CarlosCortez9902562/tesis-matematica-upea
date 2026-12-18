"""Aula T2 · PostgreSQL. La interfaz anterior se mantiene separada."""
from .settings import *
INSTALLED_APPS = [*INSTALLED_APPS, 'aula']
ROOT_URLCONF = 'aula.urls'
LOGIN_REDIRECT_URL = '/'
LANGUAGE_CODE = 'es'
TIME_ZONE = 'America/La_Paz'
DEBUG = os.getenv('AULA_DEBUG') == '1'
ALLOWED_HOSTS = os.getenv('AULA_HOSTS', 'localhost,127.0.0.1').split(',')
STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'privado' / 'static'
