> Referencia de la versión anterior. Para abrir y probar esta entrega con perfiles,
> empieza por **LEEME_PRIMERO.md**. El arranque actual utiliza el puerto **8003**.

> Para esta versión integrada, comienza por LEEME_PRIMERO.md y por INICIAR_DEMO.bat.

# Historial de Matemática por unidad educativa

Esta entrega amplía `software_matematica_demo_4A_v1.zip`, la copia guardada del
prototipo. Agrega un módulo de carga y consulta de historial por colegio.
No se ha modificado el proyecto que se ejecuta en su computadora Windows.

## Puesta en marcha en Windows

Detenga el servidor anterior con Ctrl+C. Extraiga este ZIP **en una carpeta nueva**
y abra esa carpeta en VS Code. La terminal debe estar donde aparece `manage.py`.
No sustituya su base de datos ni extraiga encima de la carpeta anterior.

```powershell
py -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe manage.py migrate --settings=config.demo_settings
.\venv\Scripts\python.exe manage.py preparar_historial_demo --settings=config.demo_settings
.\venv\Scripts\python.exe manage.py createsuperuser --settings=config.demo_settings
.\venv\Scripts\python.exe manage.py runserver --settings=config.demo_settings
```

Abra <http://127.0.0.1:8000/seguimiento/> e ingrese con el usuario creado.
Esta configuración local usa una base SQLite llamada `demo.sqlite3` en la carpeta
extraída. El comando crea únicamente un colegio ficticio. No genera calificaciones.
En Linux y macOS use `python3` para crear el entorno y `venv/bin/python` después.

La ruta `/seguimiento/` está registrada sin depender del modo de demostración.
El ejemplo anterior de 4.º A se conserva en `/demostracion/` cuando utiliza
`config.demo_settings`. Para ese recorrido ejecute también `preparar_demo`.
Si sigue apareciendo un 404 con solo `admin/`, verifique que detuvo el servidor
anterior y que está ejecutando **la carpeta nueva**, con estos archivos `config/urls.py`
y `historial/`. Cambiar DEBUG no registra rutas.

## Recorrido para el docente

1. Seleccione colegio, gestión actual, grado y paralelo.
2. Descargue la planilla. Complete la hoja **Notas**, una fila por estudiante y año.
3. Para quinto de 2026, puede registrar tercero de 2024, cuarto de 2025 y quinto de
   2026. Use el mismo código en los tres años y los cursos reales de cada gestión.
   Las repitencias y cambios de paralelo no se infieren ni se corrigen automáticamente.
4. Si un estudiante es nuevo o trasladado, registre su situación. Cargue los
   antecedentes que tenga e indique su procedencia. No invente datos faltantes.
5. En **Cargar historial Excel**, seleccione la gestión actual y el colegio,
   adjunte el archivo y pulse **Revisar archivo**. El grado y paralelo del formulario
   solo seleccionan el tablero de destino. Cada fila declara su propio curso.
6. Revise las incidencias y las acciones propuestas. Hasta confirmar no se guardan
   estudiantes ni notas. Una incidencia bloquea el lote entero.
7. Confirme y abra **Historial e intervención** para consultar la trayectoria
   y registrar el apoyo acordado por el docente.
8. En el tablero abra **Entrevistas, encuestas y anexos** para adjuntar documentos.
   La entrevista docente, la encuesta estudiantil y la prueba por contenidos son
   instrumentos distintos. Adjuntar un archivo no interpreta sus respuestas.

Para probar sin datos reales, copie las cinco filas de **Ejemplo ficticio** a
**Notas** y guarde una copia del Excel. Seleccione el colegio ficticio, gestión
2026, quinto A. El tablero mostrará tres estudiantes: uno con antecedentes de
dos gestiones, uno nuevo con T1 igual a cero y uno trasladado sin T1.

## Formato de la planilla

| Columna | Contenido |
| --- | --- |
| Código | Texto estable de hasta 30 caracteres. La identidad se separa por colegio. |
| Gestión | Año elegido en el formulario o uno de los dos anteriores. |
| Grado, Paralelo | Curso real en esa gestión. Grado entre 1 y 6 de Secundaria. |
| Situación | CONTINUA, NUEVO, TRASLADO o RETIRADO, para esa gestión. |
| T1, T2, T3, Anual | Números entre 0 y 100, hasta dos decimales, o vacíos. |
| Procedencia | Fuente o colegio de origen del antecedente, cuando corresponda. |
| Observación | Aclaración opcional de hasta 300 caracteres. |

Se permiten hasta 1500 filas por archivo de hasta 5 MB. Los encabezados no se
cambian y las fórmulas se rechazan. No se usan nombres ni números de lista para
vincular automáticamente a estudiantes. Los códigos iguales de colegios distintos
no se unen. Un traslado entre colegios requiere verificar la identidad y su fuente.

En una actualización, **la nota vacía conserva la existente**. El cero reemplaza
la nota por cero. Los demás campos se sustituyen por lo mostrado en la vista previa,
incluidos sus textos vacíos. Este recorrido no borra una nota ya registrada usando
una celda vacía. El formato no calcula el anual: transcribe el valor oficial.

Una recarga idéntica no duplica registros ni modifica su fecha. La vista previa
vence a los 30 minutos, está ligada a la sesión y se vuelve a comprobar al confirmar.
Si otra carga cambió las notas, se solicita una nueva revisión y el lote se revierte.
Los estudiantes omitidos de una planilla no se eliminan. Marque RETIRADO explícitamente
si corresponde. Los retirados del año actual no aparecen en el tablero del curso.

## Colegios y permisos

El superusuario crea cada colegio en **Colegios y accesos**, asignando un código
institucional y los usuarios que pueden consultar sus datos. Un docente necesita
estar activo, tener `is_staff`, pertenecer al colegio y contar con permisos:

| Acción | Permisos de historial |
| --- | --- |
| Consultar tablero y ficha | `view_registroanual` |
| Importar estudiantes y notas | Los anteriores más `add_alumno`, `add_registroanual`, `change_registroanual` |
| Consultar documentos | `view_registroanual`, `view_documento` |
| Adjuntar documentos | Los anteriores más `add_documento` |
| Registrar intervención | `view_registroanual`, `add_intervencion` |
| Leer intervenciones | `view_registroanual`, `view_intervencion` |

Solo el superusuario gestiona colegios y su asignación de usuarios en este módulo.
Los documentos se guardan en `archivos_privados/` y se descargan por una vista
autenticada que comprueba colegio y permisos. No hay una URL pública para esa carpeta.
Los formatos admitidos son PDF, DOCX, XLSX, MP3, M4A, MP4 y WAV de hasta 20 MB.
El archivo se adjunta como evidencia. No se transcribe ni se interpreta automáticamente.

## Límite del modelo y alcance de tesis

La carga, el historial, los documentos y el registro de intervención están implementados.
**La predicción anual con historial todavía no está entrenada ni validada.**
El nuevo tablero lo indica y no presenta porcentajes inventados. La demostración
anterior conserva su modelo ficticio que utiliza únicamente T1; no fue transformado
en un modelo institucional ni se mezcló con las notas de este módulo.

`historial.importacion.entradas_t1` prepara T1 actual y las notas de los dos años
previos. Excluye T2, T3 y anual del año objetivo. Los antecedentes deben verificarse
como disponibles al cierre de T1; la planilla por sí sola no demuestra esa fecha.
Dos años de historial son una ventana de recopilación propuesta, no una garantía
de calidad ni un requisito universal del aprendizaje automático. No tenerlos no
equivale a bajo rendimiento. La política predictiva para datos incompletos sigue
pendiente de evaluación.

Para la tesis se mantiene el estudio en la unidad educativa autorizada. Disponer
de estructura para varios colegios no demuestra validez predictiva en otros.
Para emitir alertas será necesario construir el conjunto temporal, definir la
etiqueta anual, entrenar y evaluar sin información posterior al corte, y revisar
el desempeño en cada población de aplicación.

Los registros de este módulo tienen tablas propias separadas por colegio. Los
registros previos de `academico` se conservan y no se atribuyen automáticamente a
un colegio. Migrarlos exige verificar su procedencia y correspondencias. No se
incluyen bases de datos, credenciales ni documentos reales en este ZIP.

## Comprobación

```powershell
.\venv\Scripts\python.exe manage.py check --settings=config.demo_settings
.\venv\Scripts\python.exe manage.py test --settings=config.test_settings
```

Las pruebas incluyen identidad entre gestiones, separación entre colegios,
duplicados, ceros y vacíos, fórmulas, conflictos de actualización, permisos,
documentos y exclusión de resultados posteriores a T1. La validación local usa
SQLite y Django 5.2.19. Pasaron las 79 pruebas automatizadas de esta versión y la
comprobación de migraciones. Se revisaron las tres hojas de la plantilla mediante
vistas renderizadas. La revisión de las pantallas en navegador quedó pendiente
porque el navegador local del entorno no pudo iniciarse. La operación concurrente
en PostgreSQL y el despliegue institucional no se han verificado en esta entrega.

## Corrección de lectura de Excel

Se corrigió el error de comparación entre None e int al cargar hojas sin
dimensiones declaradas, como la plantilla generada que acompaña esta versión.
El importador valida los encabezados, las filas y las columnas durante la lectura
y también admite rangos declarados incompletos. Se mantienen los límites de
1500 filas de datos y once columnas.

Las pruebas incluyen la plantilla original sin modificaciones, una carga
completa sin dimensiones y el rechazo de filas y columnas que exceden los límites.
Pasaron las 82 pruebas automatizadas del proyecto.
