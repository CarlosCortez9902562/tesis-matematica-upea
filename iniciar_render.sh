#!/usr/bin/env bash
set -euo pipefail
export DJANGO_SETTINGS_MODULE=config.render_demo
python manage.py migrate --noinput
python manage.py iniciar_aula
exec python -m gunicorn config.wsgi:application --bind "0.0.0.0:${PORT:-10000}" --workers 1 --threads 2
