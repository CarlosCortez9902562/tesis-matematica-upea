@echo off
setlocal
cd /d "%~dp0"
title Matematica - Perfiles y seguimiento
set "DEMO_PYTHON=%~dp0venv\Scripts\python.exe"

if not exist "%DEMO_PYTHON%" (
    echo Preparando el entorno de Python...
    py -m venv venv
    if errorlevel 1 goto error
)

"%DEMO_PYTHON%" -c "import django, openpyxl, defusedxml, dotenv, psycopg" 2>nul
if errorlevel 1 (
    echo Instalando las dependencias del proyecto...
    "%DEMO_PYTHON%" -m pip install -r requirements.txt
    if errorlevel 1 goto error
)

"%DEMO_PYTHON%" manage.py migrate --settings=config.demo_settings --noinput
if errorlevel 1 goto error
"%DEMO_PYTHON%" manage.py preparar_perfiles_demo --settings=config.demo_settings
if errorlevel 1 goto error

"%DEMO_PYTHON%" manage.py shell --settings=config.demo_settings -c "import sys; from django.contrib.auth import get_user_model; sys.exit(0 if get_user_model().objects.filter(is_superuser=True, is_active=True).exists() else 1)"
if errorlevel 1 (
    echo.
    echo Crea tu usuario de acceso. La clave permanece invisible al escribir.
    "%DEMO_PYTHON%" manage.py createsuperuser --settings=config.demo_settings
    if errorlevel 1 goto error
)

echo.
echo Abre esta direccion en tu navegador:
echo http://127.0.0.1:8003/
echo Deja esta ventana abierta mientras pruebas el sistema.
echo.
"%DEMO_PYTHON%" manage.py runserver 127.0.0.1:8003 --noreload --settings=config.demo_settings
if errorlevel 1 goto error
exit /b 0

:error
echo.
echo La preparacion se detuvo. Revisa el mensaje que aparece arriba.
pause
exit /b 1
