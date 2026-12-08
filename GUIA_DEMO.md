> Referencia de la versión anterior. Para abrir y probar esta entrega con perfiles,
> empieza por **LEEME_PRIMERO.md**. El arranque actual utiliza el puerto **8003**.

# Demostración de seguimiento de Matemática

La nueva entrada del historial por colegio es `/seguimiento/`. Su guía está en
`LEEME_HISTORIAL.md`. La demostración anterior se conserva en `/demostracion/`.

Esta versión amplía el proyecto recibido en `matematica_codigo_versionado_f804a48.zip`.
Incluye un tablero de curso, importación confirmada de una planilla ficticia, fichas
individuales, diagnóstico por contenido y contexto de estudio.

## Ejecutar en Windows con VS Code

Extrae este ZIP en una carpeta nueva y abre esa carpeta en VS Code. Los comandos se
ejecutan en la terminal ubicada donde aparece `manage.py`.

```powershell
py -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe manage.py migrate --settings=config.demo_settings
.\venv\Scripts\python.exe manage.py preparar_demo --settings=config.demo_settings
.\venv\Scripts\python.exe manage.py createsuperuser --settings=config.demo_settings
.\venv\Scripts\python.exe manage.py runserver --settings=config.demo_settings
```

En `createsuperuser`, elige tu usuario y contraseña de demostración. Esta
configuración utiliza `demo.sqlite3`, con estudiantes y respuestas ficticias.

Abre <http://127.0.0.1:8000/demostracion/> e inicia sesión con el usuario creado.
Puedes usar el administrador desde <http://127.0.0.1:8000/admin/> para consultar
las gestiones, los cursos, los estudiantes y sus inscripciones.

En Linux o macOS, crea el entorno con `python3 -m venv venv` y usa
`venv/bin/python` en los comandos siguientes.

## Recorrido para presentar el prototipo

1. Abre **Seguimiento del curso**. El comando preparó doce estudiantes con códigos
   `DEMO-0001` a `DEMO-0012`, inscritos en cuarto A de 2026. Al principio aparecen
   con cálculo pendiente porque todavía falta cargar sus notas.
2. Entra en **Cargar notas** y pulsa **Descargar ejemplo de 4.º A**. El mismo archivo
   está incluido en `academico/fixtures/4A_2026_FICTICIO.xlsx`.
3. Selecciona gestión 2026 y curso Cuarto A. Carga el archivo y pulsa **Revisar
   archivo**. La vista previa muestra las notas y si se creará o actualizará cada fila.
4. Pulsa **Confirmar carga y ver tablero**. Las tarjetas permiten filtrar el paralelo
   por estado. También puedes buscar un código y abrir su ficha.
5. Compara `DEMO-0001` con `DEMO-0002`. Ambos tienen T1 igual a 58 y obtienen la misma
   estimación de riesgo. Sus puntajes diagnósticos muestran contenidos distintos
   para reforzar.
6. Consulta `DEMO-0006`, que tiene T1 vacío y conserva el cálculo pendiente.
   Consulta `DEMO-0007`, cuya nota de cero se procesa como válida.
7. Carga y confirma el mismo archivo otra vez. El reporte indica doce filas sin
   cambios y conserva un solo registro de notas por inscripción.
8. En una copia del Excel, cambia un código por `DEMO-9999` o coloca 101 en T1.
   La vista previa identifica la incidencia y bloquea la confirmación. Corrige
   el dato y vuelve a cargar el archivo.

## Datos y funcionamiento

La hoja `Notas demo` tiene catorce columnas en este orden.

| Columnas | Valores |
| --- | --- |
| Código | Código con prefijo DEMO- y una inscripción activa en la gestión y curso elegidos |
| T1, T2, T3, Anual | Notas entre 0 y 100, hasta dos decimales. Vacío significa dato faltante |
| P1 a P6 | Puntajes corregidos por el docente, 0 o 1. Vacío significa sin respuesta registrada |
| Días de práctica, Confianza, Apoyo | Opciones escritas como aparecen en la hoja Encuesta, o una celda vacía |

Las hojas `Prueba diagnóstica` y `Encuesta` contienen el borrador de los instrumentos.
Hay dos ejercicios por contenido, de un punto cada uno. La ficha sugiere revisar
un contenido cuando ambos puntajes están registrados y suman menos de dos.
Los ítems incompletos se muestran como pendientes. El docente debe revisar
la pertinencia del instrumento antes de una aplicación real.

El riesgo se calcula con la regresión logística de demostración que ya incluía el
proyecto. Utiliza únicamente T1, con un corte de probabilidad de 20 % para mostrar
la alerta. T2, T3 y anual permiten mostrar el cierre ficticio. Los puntajes por
contenido y las respuestas de encuesta se utilizan en la ficha y las sugerencias
pedagógicas. El desempeño predictivo institucional sigue pendiente de evaluación.

Para demostrar otro curso, puedes crear sus estudiantes con códigos DEMO- y sus
inscripciones desde el administrador, y utilizar una copia del formato. El ejemplo
descargable siempre corresponde a cuarto A de 2026. El comando `preparar_demo`
puede repetirse y conserva las inscripciones existentes.

Al confirmar una actualización, los valores de la fila del archivo sustituyen los
anteriores, incluidos los vacíos. La vista previa vence a los treinta minutos y
la aplicación vuelve a comprobar inscripciones y cambios concurrentes antes de guardar.
Si el lote presenta una incidencia, se requiere corregir el archivo completo.

## Permisos y configuración

El recorrido usa un superusuario local. Para cuentas con permisos limitados,
la consulta requiere usuario activo de personal, `view_inscripcion` y
`view_registrodemomatematica`. La carga requiere además
`add_registrodemomatematica` y `change_registrodemomatematica`. Los enlaces al
administrador respetan sus permisos habituales.

El tablero está habilitado con `config.demo_settings`. La configuración habitual
del proyecto conserva su conexión PostgreSQL y sus rutas anteriores. La nueva
migración añade una tabla propia para los registros ficticios. La consulta
individual del modelo y las vistas previas institucionales continúan disponibles
en Inscripciones.

Esta entrega constituye el primer incremento funcional del tablero. La revisión
del instrumento para aplicación real, la evaluación predictiva con datos autorizados
y la adaptación validada a otras unidades educativas requieren trabajo posterior.

## Comprobar el código

```powershell
.\venv\Scripts\python.exe manage.py test --settings=config.test_settings
.\venv\Scripts\python.exe manage.py check --settings=config.demo_settings
```
