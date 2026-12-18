@echo off
setlocal
cd /d "%~dp0"
if exist privado\ goto no_privado
if exist ESTUDIANTES\ goto no_privado
if exist archivos_privados\ goto no_privado
if exist .env goto no_privado
if exist *.sqlite3 goto no_privado
if exist Base_escolar_privada.zip goto no_privado
if not exist config\render_demo.py goto fallo
if exist .git goto existente
git init -b demo-jurado || goto fallo
git remote add origin https://github.com/CarlosCortez9902562/tesis-matematica-upea.git || goto fallo
git add . || goto fallo
git add -f academico/fixtures/*FICTICIO.xlsx academico/fixtures/matematica_ficticia_*.xlsx historial/plantillas/*.xlsx scripts/datos_ficticios/*.csv || goto fallo
git status --short
echo.
echo Verifica que solo sea el codigo de demostracion, los formatos y datos ficticios.
choice /C SN /M "Subir a GitHub la rama demo-jurado"
if errorlevel 2 goto fin
git commit -m "Aula 2027 OL2 para Render - demo ficticia" || goto fallo
git push -u origin demo-jurado || goto fallo
echo Listo. Actualiza Render y elige demo-jurado.
goto fin
:existente
echo Esta carpeta ya tiene un repositorio. No se sobrescribe. Consulta git status.
goto fin
:no_privado
echo Detectados datos locales. Extrae este ZIP en una carpeta nueva y vacia.
goto fin
:fallo
echo No se completo. Copia el mensaje anterior al chat, sin contrasenas.
:fin
pause
