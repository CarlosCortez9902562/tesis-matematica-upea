# Aula Matemática 2027 — actualización ordinal OL2

El título de tesis y el predictor T1 se conservan. La estimación principal sigue siendo el nivel de logro de Matemática de T2 (ED, DA, DO, DP). El cambio consiste en seleccionar la primera categoría cuya probabilidad acumulada alcanza 0,50; la regla anterior de máxima probabilidad se conserva para artefactos OL1. Los otros horizontes existentes se mantienen como funciones complementarias, no como evidencia de la hipótesis de T2.

## Instalación segura (Windows)

1. Cierra el servidor Django y realiza una copia completa de tu carpeta actual, incluida la base privada. Extrae este ZIP en una carpeta distinta. No reemplaces tus bases por archivos descargados ni compartas datos privados.
2. Para conservar tu instalación existente, copia únicamente los archivos de código actualizados indicados abajo (o copia las carpetas `aula`, `scripts`, `docs` sin borrar otros archivos), y `ACTUALIZACION_MEDIANA.md`. Conserva tu `.venv`, `privado`, `.env` y `aula2027.sqlite3`. Este ZIP no contiene ninguna base SQLite, registro escolar individual ni credencial institucional.
3. Para una demostración nueva, ejecuta `INICIAR_AULA.bat`. Si usas una base ficticia anterior, `iniciar_aula` registra OL2 y la activa una sola vez si había una versión ficticia activa. No reescribe las versiones o proyecciones antiguas. Si la demostración anterior estaba desactivada, OL2 permanece inactiva para revisión. El artefacto de demostración ya está incluido y fue entrenado con datos sintéticos.
4. Para conservar tu base privada existente usa `INICIAR_PRIVADO.bat` en tu instalación original actualizada. Si estás en una copia nueva, conserva tu paquete privado original o copia tu carpeta privada desde tu respaldo autorizado, nunca desde este ZIP. No se alteró la base privada en esta entrega.

## Verificar primero

Desde PowerShell en la carpeta del software, con las dependencias de Django instaladas:

```powershell
.\.venv\Scripts\python.exe manage.py check --settings=config.aula_demo
.\.venv\Scripts\python.exe manage.py test aula --settings=config.aula_test
```

Para el análisis matemático, si falta alguna dependencia, instala `numpy pandas scipy statsmodels==0.14.6 scikit-learn==1.8.0 openpyxl`. Se mantiene la configuración de dependencias original de la aplicación; en este entorno se verificaron las versiones ya instaladas de las bibliotecas de análisis, no la instalación de Django.

```powershell
.\.venv\Scripts\python.exe -m unittest -v aula.test_analisis aula.test_mediana_pura
.\.venv\Scripts\python.exe scripts/verificar_ordinal.py --libros "C:\ruta\libros" --salida resultados_ordinal.json
```

`verificar_ordinal.py` usa los libros de 4.º y 5.º A/B, verifica la gestión, área y paralelo, coteja las hojas originales y no exporta registros individuales. La vinculación por nombre normalizado es provisional. Excluye sexto y la copia de sexto de 2024 sin metadatos.

## Cotejo de la base privada existente

El comando nuevo `cotejar_archivo` permite previsualizar la recuperación de T1/T2 faltantes en matrículas previamente vinculadas. Verifica la huella SHA-256 del archivo original, la fila, la identidad de la fuente y la matrícula. Nunca sustituye notas existentes ni cambia T3 o el cierre anual. El nuevo lector también se usa en `cargar_archivo` (carga histórica). Los adicionales requieren confirmación explícita; el flujo web ordinario conserva la revisión de incidencias y remite las diferencias al cotejo privado. No se modifican los XLSX originales.

Primero ejecutar solamente la vista previa:

```powershell
.\.venv\Scripts\python.exe manage.py cotejar_archivo "C:\ruta\libros" --settings=config.privada
```

Después de comprobar los resultados con el responsable institucional, autorizar adicionales, confirmar las identidades y guardar el respaldo, un administrador general existente podrá aplicar la recuperación de datos faltantes. Usa su nombre de usuario real; no se crean cuentas ni se solicitan credenciales en este comando.

```powershell
.\.venv\Scripts\python.exe manage.py cotejar_archivo "C:\ruta\libros" --aplicar --datos-verificados --administrador TU_USUARIO_ADMIN --settings=config.privada
```

Se conserva la huella y la fila de la fuente, se agregan incidencias de cotejo y un registro de cambio con el antes/después y el administrador. Si hay discrepancias con una nota ya registrada o una fuente no vinculada, el comando no la corrige: requiere resolución documental por separado. El comando es transaccional. Volver a ejecutarlo no duplica las notas recuperadas.

Después de verificar la base privada puedes entrenar y registrar una versión inactiva:

```powershell
.\.venv\Scripts\python.exe manage.py entrenar_t2 NSDLP --prueba 2026 --datos-verificados --settings=config.privada
```

El resultado podrá diferir del análisis de los libros por las exclusiones y los códigos institucionales. OL2 con reserva ya inspeccionada queda marcado como exploratorio y no habilitable para uso institucional. La evaluación independiente futura requerirá extender el protocolo y el rango de gestiones del comando. No editar a mano el artefacto, las métricas o sus banderas para habilitarlo.

## Evidencia de esta entrega

Se verificaron 377 filas y 364 pares (127/128/109 en 2024/2025/2026), 107 notas de T2 de 2025 con adicionales corroborados; 43 pares anteriores excluidos por coincidencia provisional de identidad; 212 pares de ajuste y 109 de reserva. MAE ordinal por moda 0,495413; por mediana 0,431193; persistencia 0,440367. La reducción observada frente a persistencia es 2,08 %, un salto de nivel menos en 109 casos. La comparación es exploratoria y no prueba superioridad estadística (intervalo de confianza previo de la diferencia: −0,1468 a 0,1284). No corresponde presentar este resultado como validación definitiva. Datos ficticios y privados permanecen separados.

`docs/evaluacion_ordinal_exploratoria.json` contiene parámetros y métricas agregadas reproducidos desde los libros, no filas ni nombres. `docs/pruebas_mediana.txt` contiene la ejecución real de 11 pruebas de la lógica matemática y documental. Se ejecutó también compileall. Las pruebas Django, el recorrido de pantallas, la aplicación de cambios a una copia de la base privada y los iniciadores .bat quedaron pendientes porque Django no estaba instalado y el acceso a paquetes de red falló. Se añadieron pruebas Django para ejecutarlas en tu equipo; no se afirma que hayan pasado.

## Archivos principales modificados

- `aula/ordinal.py`, `aula/analisis.py`, `aula/ajustar.py`, `aula/servicios.py`, `aula/horizontes.py`: inferencia, ajuste, decisión versionada, comparación y bloqueo exploratorio.
- `aula/cotejo.py`, `aula/excel.py`, `aula/management/commands/cargar_archivo.py`, `aula/management/commands/cotejar_archivo.py`: cotejo y recuperación controlada.
- `aula/management/commands/iniciar_aula.py`, `aula/modelo_mediana_2027.json`: demostración OL2.
- `aula/views.py`, `aula/templates/aula/{pronostico,curso,gestion,historia}.html`: nivel, probabilidad de esa categoría, historial y advertencias.
- `aula/test_mediana_pura.py`, `aula/test_mediana_django.py`, `aula/tests.py`, `scripts/verificar_ordinal.py`: pruebas y reproducibilidad.

No se requieren migraciones nuevas de esquema. El resto de los módulos se conserva de la versión entregada en el RAR.
