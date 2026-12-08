"""Formato de intercambio y confirmación de datos ficticios de Matemática."""

from decimal import Decimal, InvalidOperation
from io import BytesIO
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile

from django.core.exceptions import ValidationError
from django.db import transaction
from defusedxml.common import DefusedXmlException
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils.exceptions import InvalidFileException

from .importacion_matematica import MAX_DESCOMPRIMIDO, MAX_XLSX
from .models import Curso, Estudiante, GestionAcademica, Inscripcion, RegistroDemoMatematica


CABECERAS = (
    "Código", "T1", "T2", "T3", "Anual", "P1", "P2", "P3", "P4", "P5", "P6",
    "Días de práctica", "Confianza", "Apoyo",
)
CAMPOS = ("t1", "t2", "t3", "anual", "respuestas", "dias_practica", "confianza", "apoyo")
OPCIONES = {
    "dias_practica": ("Ninguno", "Uno", "Dos o tres", "Cuatro o más"),
    "confianza": ("Nada seguro", "Poco seguro", "Bastante seguro", "Muy seguro"),
    "apoyo": ("Ejemplo paso a paso", "Una pista", "Practicar con compañero", "Consultar al docente"),
}
CONTENIDOS = (
    ("Matemática financiera", "Descuentos e interés simple", "Distinguir capital, porcentaje y resultado con un ejemplo guiado."),
    ("Estadística", "Media y mediana", "Ordenar una serie corta de datos y comparar su media con su mediana."),
    ("Álgebra", "Ecuaciones y expresiones equivalentes", "Resolver una ecuación paso a paso y comprobar el resultado por sustitución."),
)
PREGUNTAS = (
    ("Matemática financiera", "Una mochila de Bs 200 tiene un descuento del 15 %. ¿Cuál es el precio final?", "Bs 170"),
    ("Matemática financiera", "Depositas Bs 500 a un interés simple del 4 % anual. ¿Cuánto tendrás en un año?", "Bs 520"),
    ("Estadística", "Calcula la media de 4, 6, 6 y 8.", "6"),
    ("Estadística", "Calcula la mediana de 3, 5, 7, 8 y 12.", "7"),
    ("Álgebra", "Resuelve 3x + 5 = 20.", "x = 5"),
    ("Álgebra", "Simplifica 2(x + 3) − x.", "x + 6"),
)


def filas_ejemplo():
    notas = (
        (58, 65, 72), (58, 48, 41), (40, 46, 49), (85, 87, 90),
        (72, 68, 75), (None, 55, 60), (0, 32, 48), (95, 92, 96),
        (51, 56, 62), (66, 70, 73), (35, 42, 46), (78, 80, 85),
    )
    respuestas = (
        (0, 0, 1, 1, 1, 1), (1, 1, 1, 1, 0, 0), (0, 0, 0, 1, 0, 1),
        (1, 1, 1, 1, 1, 1), (1, 0, 1, 1, 1, 0), (None,) * 6,
        (0, 0, 0, 0, 0, 0), (1,) * 6, (1, 0, 0, 1, 0, 1),
        (1, 1, 0, 0, 1, 1), (0, 1, 0, 0, 0, 0), (1, 1, 1, 0, 1, 1),
    )
    for indice, (t1, t2, t3) in enumerate(notas):
        anual = round((t1 + t2 + t3) / 3) if t1 is not None else None
        yield (
            f"DEMO-{indice + 1:04d}", t1, t2, t3, anual, *respuestas[indice],
            OPCIONES["dias_practica"][indice % 4],
            OPCIONES["confianza"][indice % 4],
            OPCIONES["apoyo"][indice % 4],
        )


@transaction.atomic
def preparar_inscripciones_demo():
    gestion, _ = GestionAcademica.objects.get_or_create(anio=2026)
    gestion = GestionAcademica.objects.select_for_update().get(pk=gestion.pk)
    if gestion.estado != GestionAcademica.Estado.ABIERTA:
        raise ValidationError("La gestión de demostración 2026 debe estar abierta.")
    curso, _ = Curso.objects.get_or_create(grado=4, paralelo="A")
    creadas = 0
    for fila in filas_ejemplo():
        estudiante, _ = Estudiante.objects.get_or_create(codigo=fila[0])
        if not estudiante.activo:
            raise ValidationError(f"{estudiante.codigo} está inactivo. Revísalo antes de continuar.")
        inscripcion, nueva = Inscripcion.objects.get_or_create(
            estudiante=estudiante, gestion=gestion, defaults={"curso": curso},
        )
        if inscripcion.curso_id != curso.pk:
            raise ValidationError(f"{estudiante.codigo} ya tiene inscripción en otro curso.")
        creadas += nueva
    return creadas


def crear_excel_demo():
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Notas demo"
    hoja.append(CABECERAS)
    for fila in filas_ejemplo():
        hoja.append(fila)
    hoja.freeze_panes = "B2"
    hoja.auto_filter.ref = hoja.dimensions
    for celda in hoja[1]:
        celda.font = Font(color="FFFFFF", bold=True)
        celda.fill = PatternFill("solid", fgColor="183F3B")
    for columna in "ABCDEFGHIJKLMN":
        hoja.column_dimensions[columna].width = 23 if columna in "ALMN" else 12
    instrucciones = libro.create_sheet("Instrucciones")
    for texto in (
        "DEMOSTRACIÓN CON ESTUDIANTES Y CALIFICACIONES FICTICIAS",
        "Seleccionar gestión 2026 y curso Cuarto A al cargar este ejemplo.",
        "T1, T2, T3 y Anual admiten notas entre 0 y 100, hasta dos decimales.",
        "Una celda vacía es un dato faltante. El cero es una nota válida.",
        "P1 a P6 son puntajes corregidos por el docente: 0 o 1. Vacío significa sin respuesta registrada.",
        "La predicción anual utiliza únicamente T1. Las otras notas permiten consultar el cierre ficticio.",
        "La encuesta aporta contexto pedagógico y las sugerencias se generan con reglas por contenido.",
    ):
        instrucciones.append([texto])
    instrucciones.column_dimensions["A"].width = 115
    prueba = libro.create_sheet("Prueba diagnóstica")
    prueba.append(["Ítem", "Contenido", "Pregunta", "Respuesta esperada", "Puntaje máximo"])
    for indice, (contenido, pregunta, respuesta) in enumerate(PREGUNTAS, 1):
        prueba.append([f"P{indice}", contenido, pregunta, respuesta, 1])
    prueba.append(["Borrador para demostración. Requiere revisión docente antes de una aplicación real."])
    for columna, ancho in (("A", 14), ("B", 26), ("C", 100), ("D", 26), ("E", 18)):
        prueba.column_dimensions[columna].width = ancho
    encuesta = libro.create_sheet("Encuesta")
    encuesta.append(["Campo", "Pregunta", "Opciones admitidas"])
    preguntas = (
        ("Días de práctica", "¿Cuántos días practicas Matemática fuera de clase?", "dias_practica"),
        ("Confianza", "¿Qué tan seguro te sientes al elegir el primer paso de un problema nuevo?", "confianza"),
        ("Apoyo", "¿Qué ayuda te serviría más cuando no sabes cómo empezar?", "apoyo"),
    )
    for campo, pregunta, clave in preguntas:
        encuesta.append([campo, pregunta, " / ".join(OPCIONES[clave])])
    for columna, ancho in (("A", 25), ("B", 95), ("C", 100)):
        encuesta.column_dimensions[columna].width = ancho
    salida = BytesIO()
    libro.save(salida)
    return salida.getvalue()


def decimal_nota(valor):
    if valor is None or valor == "":
        return None
    if isinstance(valor, bool):
        raise ValueError("Se requiere una nota numérica.")
    try:
        numero = Decimal(str(valor).strip())
        if not numero.is_finite() or not 0 <= numero <= 100:
            raise ValueError("La nota debe estar entre 0 y 100.")
        if numero != numero.quantize(Decimal("0.01")):
            raise ValueError("La nota admite hasta dos decimales.")
        return str(numero.quantize(Decimal("0.01")))
    except InvalidOperation:
        raise ValueError("Se requiere una nota numérica.") from None


def estado_registro(registro):
    if registro is None:
        return None
    return {
        campo: str(getattr(registro, campo))
        if campo in ("t1", "t2", "t3", "anual") and getattr(registro, campo) is not None
        else getattr(registro, campo)
        for campo in CAMPOS
    }


def validar_fila(valores):
    codigo = str(valores[0] or "").strip().upper()
    if not codigo.startswith("DEMO-"):
        raise ValueError("Utiliza un código ficticio con prefijo DEMO-.")
    datos = dict(zip(("t1", "t2", "t3", "anual"), map(decimal_nota, valores[1:5])))
    respuestas = []
    for valor in valores[5:11]:
        puntaje = decimal_nota(valor)
        if puntaje not in (None, "0.00", "1.00"):
            raise ValueError("P1 a P6 admiten 0, 1 o una celda vacía.")
        respuestas.append(None if puntaje is None else int(Decimal(puntaje)))
    datos["respuestas"] = respuestas
    for campo, valor in zip(OPCIONES, valores[11:14]):
        texto = str(valor or "").strip()
        if texto and texto not in OPCIONES[campo]:
            raise ValueError(f"Opción de encuesta inválida en {campo}. Revisa la hoja Encuesta.")
        datos[campo] = texto
    return codigo, datos


def previsualizar_demo(archivo, gestion, curso):
    """Valida el libro completo sin escribir registros. Una incidencia bloquea la carga."""
    if not archivo.name.lower().endswith(".xlsx") or not 0 < archivo.size <= MAX_XLSX:
        raise ValidationError("Selecciona un archivo XLSX de hasta 5 MB.")
    try:
        with ZipFile(archivo) as contenedor:
            if sum(item.file_size for item in contenedor.infolist()) > MAX_DESCOMPRIMIDO:
                raise ValidationError("El contenido descomprimido supera 25 MB.")
        archivo.seek(0)
        libro = load_workbook(archivo, read_only=True, data_only=False, keep_links=False)
    except (BadZipFile, OSError, ValueError, KeyError, ParseError, DefusedXmlException, InvalidFileException) as error:
        raise ValidationError("El archivo no es un libro XLSX legible.") from error
    filas, incidencias = [], []
    try:
        if "Notas demo" not in libro.sheetnames:
            raise ValidationError("Falta la hoja Notas demo. Descarga el ejemplo para usar el formato.")
        hoja = libro["Notas demo"]
        if hoja.max_row > 501 or hoja.max_column > len(CABECERAS):
            raise ValidationError("Se admiten hasta 500 estudiantes y las 14 columnas del ejemplo.")
        iterador = hoja.iter_rows(values_only=True)
        if tuple(next(iterador, ())) != CABECERAS:
            raise ValidationError("Los encabezados no coinciden con el ejemplo descargable.")
        inscripciones = {
            inscripcion.estudiante.codigo: inscripcion
            for inscripcion in Inscripcion.objects.filter(gestion=gestion, curso=curso)
            .select_related("estudiante", "registro_demo")
        }
        encontrados = set()
        for numero, valores in enumerate(iterador, 2):
            if all(valor is None for valor in valores):
                continue
            try:
                codigo, datos = validar_fila(valores)
                if codigo in encontrados:
                    raise ValueError(f"{codigo} está repetido en el archivo.")
                encontrados.add(codigo)
                inscripcion = inscripciones.get(codigo)
                if inscripcion is None or not inscripcion.estudiante.activo:
                    raise ValueError(f"{codigo} requiere una inscripción activa en el curso y gestión elegidos.")
                anterior = estado_registro(getattr(inscripcion, "registro_demo", None))
                if anterior == datos:
                    accion = "Sin cambios"
                elif anterior:
                    accion = "Actualizar"
                else:
                    accion = "Crear"
                filas.append({
                    "numero": numero, "codigo": codigo, "inscripcion_id": inscripcion.pk,
                    "datos": datos, "anterior": anterior, "accion": accion,
                })
            except ValueError as error:
                incidencias.append({"fila": numero, "mensaje": str(error)})
        if not filas and not incidencias:
            raise ValidationError("El archivo no contiene estudiantes.")
    except (BadZipFile, OSError, ValueError, KeyError, ParseError, DefusedXmlException, InvalidFileException) as error:
        raise ValidationError("El archivo no es un libro XLSX legible.") from error
    finally:
        libro.close()
    return {
        "filas": filas, "incidencias": incidencias,
        "gestion_id": gestion.pk, "curso_id": curso.pk,
        "archivo": Path(archivo.name).name[:255],
    }


@transaction.atomic
def confirmar_demo(previsualizacion):
    gestion = GestionAcademica.objects.select_for_update().filter(pk=previsualizacion["gestion_id"]).first()
    if gestion is None or gestion.estado != GestionAcademica.Estado.ABIERTA:
        raise ValidationError("La gestión se cerró. Genera una nueva vista previa en una gestión abierta.")
    if previsualizacion["incidencias"]:
        raise ValidationError("Corrige las incidencias y vuelve a cargar el archivo.")
    creados, actualizados, iguales = 0, 0, 0
    for fila in previsualizacion["filas"]:
        inscripcion = Inscripcion.objects.select_for_update().select_related("estudiante").filter(pk=fila["inscripcion_id"]).first()
        if (
            inscripcion is None
            or inscripcion.gestion_id != gestion.pk
            or inscripcion.curso_id != previsualizacion["curso_id"]
            or inscripcion.estudiante.codigo != fila["codigo"]
            or not inscripcion.estudiante.activo
        ):
            raise ValidationError("Una inscripción cambió. Genera una nueva vista previa.")
        registro = RegistroDemoMatematica.objects.filter(inscripcion=inscripcion).first()
        actual = estado_registro(registro)
        if actual == fila["datos"]:
            iguales += 1
            continue
        if actual != fila["anterior"]:
            raise ValidationError("Los datos cambiaron desde la vista previa. Revisa de nuevo el archivo.")
        if registro is None:
            registro = RegistroDemoMatematica(inscripcion=inscripcion)
            creados += 1
        else:
            actualizados += 1
        for campo, valor in fila["datos"].items():
            setattr(registro, campo, valor)
        registro.archivo_origen = previsualizacion["archivo"]
        registro.save()
    return creados, actualizados, iguales


def resumir_diagnostico(registro):
    respuestas = registro.respuestas if registro else [None] * 6
    resultados = []
    for indice, (nombre, tema, sugerencia) in enumerate(CONTENIDOS):
        puntajes = respuestas[indice * 2:indice * 2 + 2]
        evaluados = sum(valor is not None for valor in puntajes)
        obtenido = sum(valor or 0 for valor in puntajes)
        resultados.append({
            "nombre": nombre, "tema": tema, "obtenido": obtenido,
            "evaluados": evaluados, "completo": evaluados == 2,
            "porcentaje": obtenido * 50,
            "reforzar": evaluados == 2 and obtenido < 2,
            "sugerencia": sugerencia,
        })
    return resultados
