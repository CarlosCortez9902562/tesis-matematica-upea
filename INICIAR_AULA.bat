@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    py -3.12 -m venv .venv || python -m venv .venv || goto fallo
)
set "PY=.venv\Scripts\python.exe"
if not exist .venv\aula-2027.ok (
    "%PY%" -m pip install -r requirements.txt || goto fallo
    echo listo>.venv\aula-2027.ok
)
set "DJANGO_SETTINGS_MODULE=config.aula_demo"
"%PY%" manage.py migrate --noinput || goto fallo
"%PY%" manage.py iniciar_aula || goto fallo
echo Abra http://127.0.0.1:8012/ y deje abierta esta ventana.
echo Usuarios ficticios: admin, docente o estudiante. Clave: Practica-26!
"%PY%" manage.py runserver 127.0.0.1:8012 --noreload
:fallo
pause
