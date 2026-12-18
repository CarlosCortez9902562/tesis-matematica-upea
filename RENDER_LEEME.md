# Publicar la demostración OL2 para la tutora

Usar solamente una extracción nueva de este ZIP. No copiar bases reales, nombres, notas ni archivos privados. El archivo de evaluación exploratoria institucional no se incluye en esta versión web.

1. En Windows, ejecutar SUBIR_DEMO_GITHUB.bat. Si Git solicita acceso, iniciar sesión en el navegador con la cuenta propietaria. La rama nueva demo-jurado no sustituye main y no se fuerza ninguna actualización. Revisar el listado antes de confirmar.
2. En Render, usar el repositorio tesis-matematica-upea, Language Python 3, Branch demo-jurado, Root Directory vacío.
3. Build Command: `pip install -r requirements-render.txt && python manage.py collectstatic --noinput`
4. Start Command: `bash iniciar_render.sh`
5. Environment Variables:
   - DJANGO_SETTINGS_MODULE = config.render_demo
   - DJANGO_SECRET_KEY = Generate (una clave aleatoria larga)
   - DEMO_DOCENTE_PASSWORD = una clave privada de al menos 12 caracteres.
   - DEMO_ESTUDIANTE_PASSWORD = otra clave de al menos 12 caracteres.
   - DEMO_ADMIN_PASSWORD = opcional. Si se omite, el administrador se crea con una clave aleatoria y no se comparte.
   - PYTHON_VERSION = 3.12.10
6. Seleccionar Free (si está disponible) antes de desplegar. Revisar los costes.
7. Al terminar, Render muestra el enlace HTTPS. Ingresar como docente con la clave elegida. El usuario estudiante también está disponible. No compartir credenciales de administración ni usar cuentas del colegio.
8. Probar la página en una ventana privada antes de enviar el enlace a la tutora.

La base SQLite ficticia se crea en el arranque. En una instancia sin disco persistente los cambios pueden perderse tras un reinicio o despliegue. No es una instalación institucional. La clave de cada cuenta se asigna al crear la base, no se rota automáticamente al cambiar variables. El entorno Render requiere comprobar el resultado real de construcción y arranque.
