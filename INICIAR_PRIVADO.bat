@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    py -3.12 -m venv .venv || python -m venv .venv || goto fallo
)
set "PY=.venv\Scripts\python.exe"
if not exist .venv\privada-2027.ok (
    "%PY%" -m pip install -r requirements.txt pyzipper==0.4.0 || goto fallo
    echo listo>.venv\privada-2027.ok
)
"%PY%" instalar_privado.py || goto fallo
echo Abra http://127.0.0.1:8013/ y mantenga la ventana abierta.
"%PY%" manage.py runserver 127.0.0.1:8013 --insecure --noreload --settings=config.privada
:fallo
pause
