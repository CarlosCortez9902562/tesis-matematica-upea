@echo off
setlocal
cd /d "%~dp0"
if not exist "manage.py" goto error
if not exist "venv\Scripts\python.exe" goto error
if not exist "demo.sqlite3" goto error
set "PAQUETE=Notas_y_Aptitudes_NSDLP_2024_2026.zip"
if not exist "%PAQUETE%" goto error
"venv\Scripts\python.exe" manage.py completar_notas_nsdlp "%PAQUETE%" --aplicar --settings=config.demo_settings
if errorlevel 1 goto error
pause
exit /b 0
:error
echo La carga se detuvo. Revisa los mensajes y los pasos de LEEME_ACTUALIZACION.txt.
pause
exit /b 1
