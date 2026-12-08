# Matemática · Perfiles y seguimiento, versión 5

Esta entrega amplía el prototipo de seguimiento con cuatro perfiles,
cuentas individuales y permisos por unidad educativa, gestión y curso. Conserva
el seguimiento, los historiales, los diagnósticos y el importador de la versión 3.

## Abrir en Windows

1. Extrae este ZIP en una **carpeta nueva**, por ejemplo `matematica_v5`.
   Mantén tu carpeta anterior como respaldo.
2. Abre **INICIAR_DEMO.bat**, junto a `manage.py`. Requiere Python instalado y
   conexión para instalar las dependencias la primera vez.
3. El arranque prepara el entorno, aplica las migraciones y crea los datos
   ficticios. Si falta una cuenta administradora, te pide crearla. Escribe tu
   usuario y contraseña. La contraseña permanece invisible mientras la escribes.
4. Cuando indique que el servidor está listo, abre
   **http://127.0.0.1:8003/**. Inicia sesión con tu administrador.
5. Mantén la terminal abierta mientras pruebas. Para detenerlo, pulsa Ctrl+C.

Los datos locales se guardan en `demo.sqlite3`. El ZIP se entrega sin bases de
usuarios ni contraseñas predefinidas. Si 8003 está ocupado, cierra el servidor de
esta demostración que esté usando ese puerto. En PowerShell ejecuta siempre
Python seguido de `manage.py` y sus argumentos.

### Alternativa en la terminal de VS Code

Abre la carpeta que contiene `manage.py` y ejecuta los comandos uno por uno.

```powershell
py -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe manage.py migrate --settings=config.demo_settings
.\venv\Scripts\python.exe manage.py preparar_perfiles_demo --settings=config.demo_settings
.\venv\Scripts\python.exe manage.py createsuperuser --settings=config.demo_settings
.\venv\Scripts\python.exe manage.py runserver 127.0.0.1:8003 --settings=config.demo_settings
```

`createsuperuser` se necesita para crear la primera cuenta. El BAT comprueba si
ya existe un administrador activo antes de pedirlo nuevamente.

## Probar las mejoras de la versión 5

En **Cargar calificaciones** elige unidad, gestión, grado y paralelo. En el apartado
**Autoevaluación de aptitudes**, elige el trimestre y pulsa **Descargar Excel de aptitudes**.
Verás los códigos ya inscritos y nueve preguntas del grado. Pide a cada estudiante
marcar la frecuencia con que realiza cada tarea por su cuenta. Deja vacíos los
contenidos que aún no se trabajaron. Sube el archivo en ese mismo apartado,
elige **Revisar aptitudes** y confirma. Abre una ficha del curso para ver las
respuestas por tema y trimestre. El estudiante también las ve en su propio panel.
Las preguntas son una propuesta para revisión docente basada en el PDF entregado,
páginas impresas 39–45. La autoevaluación expresa la percepción personal. La
predicción anual de demostración sigue usando T1.

En **Grupos**, el administrador busca, crea y edita los grupos en el mismo panel.
En **Académico → Unidades educativas → Eliminar unidad**, revisa las cantidades y
escribe el código institucional para confirmar la eliminación permanente de sus
cuentas, estudiantes, notas, evaluaciones y documentos. Para probar la baja,
crea una unidad ficticia adicional.

Para conservar los datos locales de la versión 4, detén su servidor. Extrae esta
versión en otra carpeta y, antes del primer arranque, copia allí el archivo
`demo.sqlite3` y la carpeta `archivos_privados` de la instalación anterior si
existen. Conserva el original como respaldo. El BAT aplica las migraciones nuevas
0007 y 0008 e inicia el servidor en el puerto 8003.

## Probar los cuatro perfiles

| Perfil | Destino y facultades |
| --- | --- |
| Administrador general | Todas las unidades, Cuentas, Grupos, Académico, seguimiento y cargas |
| Director | Su unidad, cursos, docentes, estudiantes, asignaciones, inscripciones y notas |
| Docente | Sus cursos asignados por gestión, alta de estudiantes, Excel y seguimiento |
| Estudiante | Sus notas, fortalezas, contenidos por reforzar y recomendaciones |

Desde **Cuentas**, abre una cuenta ficticia de Director, Docente o Estudiante y
pulsa **Restablecer contraseña**. Se muestra una clave individual de 20 letras,
solo en esa respuesta. Entrega o copia esa clave antes de continuar. Cierra sesión
y entra con el usuario mostrado y esa clave. El sistema exige cambiarla antes de
acceder al panel. Cada restablecimiento invalida la clave anterior.

El administrador puede registrar otras cuentas desde Cuentas y Académico. El
director puede dar de alta docentes y estudiantes. El docente puede dar de alta
estudiantes. La entrega inicial se muestra al autor autorizado del alta. Las
recargas que reutilizan una cuenta conservan sus credenciales.

La unidad ficticia tiene dos docentes, uno para los paralelos A y otro para B,
con asignaciones a los seis grados de 2026. Existen cursos **1.º–6.º A/B**. La
población de demostración de la tesis sigue en **4.º, 5.º y 6.º A y B**, con 72
estudiantes, 186 registros anuales y 540 resultados diagnósticos. Los cursos
adicionales comienzan vacíos. Hay un retirado por curso, visible al incluirlos.

La generación inicial crea claves aleatorias y guarda sus hashes. El comando de
preparación no imprime claves. Para probar cuentas precargadas usa el flujo de
restablecimiento del administrador descrito arriba.

## Recorrido de prueba

1. Entra como administrador, abre Académico y registra una unidad con código
   institucional estable, nombre, año de creación y primer director. El nombre se
   normaliza a mayúsculas. Ambos registros se guardan juntos.
2. Conserva las credenciales entregadas y entra como director. Crea un curso,
   registra un docente con asignación inicial y un estudiante inscrito.
3. Entra como docente. Comprueba sus cursos asignados. Un curso nuevo lo deja
   asignado a su cuenta. La vinculación a un curso existente corresponde al
   director o administrador. Registra un estudiante o usa Altas en bloque.
4. En Altas en bloque, fija unidad, gestión y curso según el catálogo. Descarga
   la plantilla de Cursos, Docentes o Estudiantes. Sube el XLSX, revisa cada fila
   y confirma. Repite el mismo archivo y comprueba que reutiliza las identidades.
5. En Seguimiento, consulta quinto A y compara los casos `DEMO-5A-003` y
   `DEMO-5A-004`. Comparten T1, pero sus diagnósticos muestran fortalezas distintas.
6. Descarga el Excel ficticio del curso. Usa Cargar notas, revisa y confirma.
   Una nota vacía conserva el dato previo. Cero es una nota válida. El alta de
   estudiantes nuevos en la nómina actual genera cuentas y entrega sus claves
   una vez. La cuenta se conserva al cambiar de curso o gestión.
7. Entra como estudiante y revisa Mi seguimiento académico. No dispone de
   funciones de edición, documentos internos ni intervenciones reservadas.
8. Entra como personal y prueba las dos herramientas de Matemática. Selecciona
   un curso autorizado antes de leer un archivo o simular con T1.

## Dos flujos de Excel

**Catálogos:** altas de cursos, docentes y estudiantes, con contexto fijado en la
pantalla, vista previa y confirmación. Los docentes solo dan de alta estudiantes
como personas. Las claves quedan fuera de las planillas y exportaciones.

**Calificaciones:** una planilla por unidad, gestión, curso y paralelo. Incluye la
nómina completa del curso. Se mantienen las siete hojas Curso, Notas, Historial,
Diagnostico, Encuesta, Instrumento e Instrucciones. Los formatos antiguos admitidos
siguen funcionando. Las nuevas plantillas rotulan «Código de curso».

Todas las filas actuales de Notas pertenecen al grupo seleccionado. Historial
admite otros grados o paralelos de esos mismos códigos en años anteriores. No
se mezclan identidades de unidades distintas. Si un estudiante ya está inscrito
en otro curso de esa gestión, el director o administrador debe tramitar primero
el cambio de curso. Ese movimiento conserva notas, cuenta e historial.

En las planillas propias se aceptan notas numéricas entre 0 y 100, hasta dos
decimales. Se rechazan fórmulas, duplicados e incidencias antes de confirmar.
La confirmación vuelve a comprobar permisos, asignaciones y cambios de datos.
No guardes claves ni documentos personales en las plantillas de prueba.

Los límites conservados son 5 MB por archivo, 1500 filas en Notas y en Historial,
y 15000 en Diagnostico. Los catálogos admiten hasta 1000 filas.

## Herramientas e indicadores

**Vista previa XLSX de Matemática** reutiliza el lector institucional de
CENTRALIZADOR 2024, BOLETIN 2025–2026 y hojas CZ compatibles. Presenta cobertura,
incidencias y detalle únicamente del curso autorizado. Los códigos sin vínculo
verificado quedan pendientes. El libro puede contener más hojas, pero los
resultados se limitan al contexto seleccionado. La vista previa es de lectura.

**Predicción anual de Matemática** permite introducir T1 entre 0 y 100 o tomar T1
de una fila válida del lector. La nota manual y la leída usan el mismo cálculo.
Los valores de otros periodos solo aparecen si el lector puede verificarlos.
Las hojas CZ del lector actual aportan T1. El piloto T1 + T2 → T3 conserva su
identificación trimestral y su descarga para los casos completos autorizados.

El objetivo anual se mantiene **T1 → resultado anual**. La etiqueta observada es
1 si la nota anual válida es menor a 51, y 0 desde 51. Una anual ausente queda sin
etiqueta. El corte de alerta del modelo ficticio es **20 %**. Son criterios
distintos. La gestión de consulta y la gestión de entrenamiento se rotulan por
separado. T2, T3 y la anual de la gestión objetivo no entran en el cálculo anual.

Las probabilidades del modelo ficticio se habilitan solo en el entorno local de
demostración y para unidades marcadas como ficticias. Para un archivo de prueba,
marca además que contiene exclusivamente datos ficticios. Los archivos
institucionales muestran **Predicción pendiente de validación**. El guardado de
notas se realiza por Cargar notas y su confirmación.

Los cuadros distinguen registros guardados y archivos en vista previa. Muestran
cobertura por periodo y cifras con sus denominadores. El porcentaje de anuales
menores a 51 usa como base las anuales válidas del grupo visible.

## Datos existentes y migraciones

Antes de actualizar una instalación con datos, detén el servidor y respalda su
base y archivos adjuntos. Prueba la migración en una copia. Usa la configuración
de esa instalación. No reemplaces su `.env` ni copies una base desconocida.

Se reutilizan los modelos de gestiones y cursos de `academico`. La nómina
institucional histórica sigue en `historial.Alumno` y `RegistroAnual`. La nómina
anterior `academico.Estudiante` se conserva para su recorrido original. No se
fusionan automáticamente personas de ambas nóminas a partir de un código.

Las migraciones de perfiles son `cuentas/0002` e `historial/0003` a `0006`. Añaden
perfiles y vínculos, cursos por unidad y gestión, asignaciones, documentos por
curso y movimientos de inscripción. La migración de datos vincula los registros
anteriores con su oferta de curso y conserva notas e identidades. El año de
creación de una institución real queda por completar si antes no existía.

Desde Cuentas → Configurar perfil se asignan rol y ámbito a cuentas anteriores.
Por compatibilidad se conserva el recorrido de personal antiguo sin perfil con
sus permisos explícitos. El nuevo inicio de sesión requiere un perfil configurado.
Los perfiles académicos configurados no acceden a la administración nativa. El
administrador conserva Grupos y las gestiones escolares mediante Django.

Los retiros y las bajas son lógicos para conservar referencias históricas. Una
unidad operativa conserva al menos un director activo. Las altas acopladas son
transaccionales, con restricciones únicas y reintentos acotados ante bloqueos.

## Inventario de cambios

| Componente | Función |
| --- | --- |
| cuentas | Autenticación, cuatro paneles, Cuentas, contraseñas, roles y alcance |
| cuentas/services.py | Altas transaccionales, códigos, usuarios y credenciales |
| cuentas/catalogos.py | Plantillas, vista previa y confirmación de altas en bloque |
| cuentas/herramientas.py | Lector institucional y simulador integrados en los paneles |
| historial | Seguimiento, planillas, notas, diagnósticos y documentos existentes |
| academico | Gestiones, cursos originales y lector institucional reutilizados |
| plantillas y estilos compartidos | Navegación por perfil, formularios, tablas y móvil |

## Validación y pendientes

La entrega incluye 116 pruebas automatizadas: compatibilidad del proyecto previo,
aislación entre unidades/cursos, perfiles, acceso directo, último director activo,
reutilización de cuentas y claves, migración de datos, cargas repetidas, alcance
al confirmar, formatos CENTRALIZADOR/BOLETIN/CZ, nota cero y anuales 50, 51 y
pendiente. Se revisan los cuatro paneles en navegador y a 390 píxeles de ancho.

```powershell
.\venv\Scripts\python.exe manage.py test --settings=config.test_settings
.\venv\Scripts\python.exe manage.py check --settings=config.demo_settings
.\venv\Scripts\python.exe manage.py makemigrations --check --dry-run --settings=config.demo_settings
```

Pendientes expresos:

- Entrenar y validar el modelo con datos institucionales autorizados. El historial
  y el diagnóstico todavía no son variables del modelo ficticio basado en T1.
- Validación docente de instrumentos y recomendaciones. Los contenidos de 4.º–6.º
  conservan la organización de la versión 3 basada en `4096.pdf`, páginas 42–45.
  Para 1.º–3.º la plantilla diagnóstica queda pendiente de su catálogo curricular.
- «Historia por unidad educativa» queda identificado como función futura.
- Prueba del BAT en Windows y concurrencia real en PostgreSQL. La verificación de
  esta entrega se realizó con SQLite. El entorno de demostración usa configuración
  local y no constituye una instalación pública de producción.
