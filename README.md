# Aula Matemática 2027 · Guía de uso local

## Primera instalación en Windows

1. Instala Python 3.12 de 64 bits con el lanzador py. La primera instalación requiere internet. Cierra otras versiones que usen el mismo puerto con Ctrl+C en su consola.
2. Haz clic derecho en Aula_Matematica_2027.zip y elige «Extraer todo». Usa una carpeta nueva, por ejemplo C:\Tesis. Entra en Aula_2027. Allí están manage.py y los dos iniciadores.
3. Para el ensayo abre INICIAR_AULA.bat con doble clic. Deja la ventana abierta. Cuando veas «Starting development server», entra en http://127.0.0.1:8012/ en esa misma PC.
4. Inicia con admin, docente o estudiante. La clave común exclusiva del ensayo es Practica-26! Cambia de rol con Salir o usa una ventana privada. La base ficticia aula2027.sqlite3 conserva los cambios. Para un ensayo limpio extrae el ZIP en otra carpeta.
5. Detén el servidor con Ctrl+C. Si aparece un error, conserva el mensaje completo sin contraseñas ni datos personales. Si el navegador muestra otra versión, comprueba que indique el puerto 8012. Esta edición inicia en la raíz /.

## Ensayo ante el jurado

1. Con admin, abre Gestión escolar y crea 2028 para practicar sin cambiar la gestión 2027. En Permisos por curso elige docente y 4.º A de 2027. En Cursos, entra en Revisar planilla y descarga el Excel. Escribe 64 en T1 de la última fila y revisa la vista previa. Para el siguiente ejercicio deja esa revisión sin confirmar.
2. Con docente entra en 4.º A y abre DEMO-4A-08. Registra T1 = 63 y guarda. Alterna T2, T3 y Nota final. La nota estimada y las probabilidades de nivel provienen de modelos diferentes. Revisa la fecha, el corte y la versión. Registra T2 observado = 74. En Historial comprueba las tres predicciones iniciales y las dos actualizadas. Las estimaciones nunca se escriben en notas oficiales.
3. En Estadísticas selecciona 4.º A, 2027 y T1. Compara el número de notas válidas antes de interpretar la línea. En la ficha de DEMO-4A-01 abre Puntajes por tema y revisa la evidencia. Para crear una nueva práctica selecciona una observación, indica el objetivo, escribe un ejercicio y pulsa Asignar actividad. También hay una práctica ya preparada para esta cuenta.
4. Con estudiante, prueba Mi curso, Mi progreso y Mi perfil. Cambia el apodo y prueba con una imagen ficticia. En Mis prácticas abre la ecuación, explica tus pasos y envía la respuesta. Vuelve como docente a Por devolver, entra en la ficha y publica una devolución. Vuelve a entrar como estudiante para leerla. En PC puedes simular un teléfono desde las herramientas de desarrollo del navegador.
5. El administrador puede desactivar el modelo ficticio para demostrar cómo el seguimiento sigue disponible cuando falta una predicción. Vuelve a habilitarlo para la siguiente presentación. Las capturas en docs corresponden exclusivamente a la simulación.

## Planillas y ponderación

- Cada planilla corresponde a una unidad, gestión, grado y paralelo. Conserva encabezados y códigos. Usa valores numéricos, sin fórmulas. Primero revisa el lote y luego confirma. Un cero es una calificación válida. El Excel de notas exige T1 en las filas incluidas. Retira las filas que aún no tengan T1. Las otras columnas vacías conservan la nota anterior. Para corregir una nota registrada debes explicar el motivo.
- El docente abre Unidades y puntajes desde su curso. Marca el avance y descarga el libro de temas. En la hoja Unidades usa el selector o copia el texto exacto de Temas. Escribe una fecha de esa gestión, puntos, máximo y el peso opcional. Se admite un puntaje por estudiante, fecha y tema. Puedes repetir el código si cambia el tema o la fecha. Revisa y confirma. Para corregir abre la ficha y deja el motivo.
- Para ensayar la ponderación en una ficha sin notas, registra dos ejercicios de T1 con 8 de 10 y 15 de 20, pesos 40 y 60. Indica qué regla usa el docente y pulsa Calcular borrador. Revisa el resultado de 77 puntos y confirma solo si corresponde al T1 oficial. Los ejercicios sin peso quedan para diagnóstico. Si se corrige una evidencia, vuelve a revisar el cálculo. El histórico carece de desglose por tema y el modelo solo recibe notas oficiales.
- El catálogo resume Matemática de 4.º y 5.º según las páginas impresas 42 a 44 de Planes y Programas. Los temas están en historial/contenidos.py. Ecuaciones de primer grado se conserva como diagnóstico de conocimientos previos. La organización debe cotejarse con la planificación del docente para 2027.

## Instalación privada solo para el responsable

1. Conserva una copia de los archivos originales. Usa una carpeta local privada, fuera de Git y de carpetas sincronizadas. Copia Base_escolar_privada.zip SIN extraerla al lado de manage.py. El archivo está cifrado con AES-256. Protege también la PC porque al abrirlo se crea una base SQLite local sin cifrado propio.
2. Abre INICIAR_PRIVADO.bat. Introduce la clave de apertura que recibiste por separado y pulsa Enter. No se ven los caracteres. La primera vez crea tu usuario administrador, correo opcional y contraseña personal. El programa genera una clave interna y solo extrae el paquete si todavía no existe la base.
3. Cuando el servidor esté listo entra en http://127.0.0.1:8013/ con tu cuenta nueva. No uses las cuentas del ensayo. El servidor solo escucha en tu equipo. No expongas este servidor de desarrollo a internet.
4. Abre Cuentas individuales, busca por nombre o código y verifica la identidad con el responsable antes de habilitar el acceso. En Restablecer clave se genera una clave temporal individual que se entrega en privado. Al ingresar se exige cambiarla. Solo el administrador puede rectificar un nombre con motivo. Las fuentes originales se conservan.
5. En Cuenta e inscripción elige el curso confirmado de 2027. Reutiliza el código del catálogo cuando exista y deja el campo de nombre vacío para conservarlo. Verifica primero los casos dudosos. El mismo código conserva la cuenta y sus gestiones. Para un ingreso nuevo asigna un código libre y el nombre oficial verificado. No se realizó promoción automática. Crea la cuenta docente y asigna otros cursos en Permisos por curso.
6. Consulta los archivos de la carpeta privado. resumen.csv muestra la carga inicial, segunda_carga.csv muestra la repetición, control_filas.csv identifica qué se aceptó y revision.csv detalla las incidencias por fila original. evaluacion.json contiene las métricas. No cargues estos informes como planillas de curso.
7. La versión institucional de T2 queda inactiva por su desempeño frente a la referencia. No uses sus resultados para decidir promoción. Faltan datos suficientes de T3 y cierre anual en 2026. Verifica discrepancias, escala, regla anual y uso autorizado con el responsable antes de una nueva evaluación. La fase de 2027 comienza vacía. No presentes datos personales ante el jurado.
8. Detén el servidor antes de respaldar la carpeta privado. Protege los respaldos y la clave del paquete. La carpeta incluye nombres, notas, fotos y otras evidencias si se registran. No compartas el archivo privado, la carpeta de instalación ni la clave.

## Reproducción técnica

Desde PowerShell abierto en la carpeta que contiene manage.py, para iniciar manualmente la simulación ejecuta una línea por vez.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate --settings=config.aula_demo
.\.venv\Scripts\python.exe manage.py iniciar_aula --settings=config.aula_demo
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8012 --settings=config.aula_demo --noreload
```

Para comprobar las pruebas y reproducir el análisis instala las dependencias estadísticas en el mismo entorno.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-analisis.txt
.\.venv\Scripts\python.exe manage.py test aula --settings=config.aula_test
.\.venv\Scripts\python.exe manage.py test academico cuentas historial test_evaluar_matematica --settings=config.test_settings
```

La inferencia local lee parámetros JSON. El entrenamiento en aula/ajustar.py usa mínimos técnicos de 20 filas de ajuste y 10 de prueba. La regresión ordinal requiere representación de cada nivel y convergencia. La función paquete conserva el formato de la versión T2 original para su activación. La función sinteticos usa la semilla 701. El uso de un candidato siempre requiere revisión. Los mínimos técnicos por sí solos no acreditan utilidad.

Para auditar de nuevo utiliza una copia privada de trabajo. El comando cargar_archivo procesa los boletines CENTRALIZADOR y BOLETIN con FILIACION, y los catálogos previos de códigos. Sin --aplicar revierte la transacción pero vuelve a escribir los CSV de revisión y resumen. Con --aplicar guarda las altas y cierra 2024–2026. No lo ejecutes sobre la base de uso habitual. La orden de evaluación vuelve a escribir el JSON de métricas. La opción --registrar-verificado guarda un candidato inactivo tras la revisión de fuentes.

```powershell
.\.venv\Scripts\python.exe manage.py cargar_archivo .\privado\boletines .\privado\catalogos --settings=config.privada
.\.venv\Scripts\python.exe manage.py evaluar_aula NSDLP --settings=config.privada
```

El proyecto conserva los módulos previos y las migraciones. Esta entrega utiliza SQLite local en instalaciones separadas. La configuración config.aula admite un entorno PostgreSQL independiente y requiere su propia configuración. No se incluye un despliegue público.
