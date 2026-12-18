import os
os.environ.setdefault('DJANGO_SECRET_KEY','solo-demo-local-t2')
for key in ('DB_NAME','DB_USER','DB_PASSWORD','DB_HOST','DB_PORT'):
    os.environ.setdefault(key,'')
from .aula import *
DEBUG = True
DATABASES = {'default': {'ENGINE':'django.db.backends.sqlite3','NAME': BASE_DIR / 'aula2027.sqlite3'}}
