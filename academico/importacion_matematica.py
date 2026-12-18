import re
from collections import Counter, defaultdict
from contextlib import ExitStack, closing
from math import isfinite
from unicodedata import normalize
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile

from django.core.exceptions import ValidationError
from defusedxml.common import DefusedXmlException
from openpyxl import load_workbook
from openpyxl.utils import coordinate_to_tuple
from openpyxl.utils.exceptions import InvalidFileException

from .models import Curso, GestionAcademica, Inscripcion


FORMATOS = {
    "CENTRALIZADOR": ({2024}, (12, 15, 18, 20)),
    "BOLETIN": ({2025, 2026}, (12, 16, 20, 23)),
}
PERIODOS = ("T1", "T2", "T3", "Anual")
NOMBRE_CZ = re.compile(r"CZ\s*([1-6])\s*[º°]\s*([A-Z0-9]{1,10})")
ENCABEZADOS_T1_CZ = {"1ER TRIMESTRE", "1º TRIMESTRE", "1° TRIMESTRE", "PRIMER TRIMESTRE"}
CELDA_VACIA = "Celda vacía"
FORMULA_SIN_RESULTADO = "Fórmula sin resultado almacenado"
VALOR_NO_NUMERICO = "Valor no numérico"
METADATOS = (
    ("gestion", "Gestión", 2, {2024, 2025, 2026}),
    ("grado", "Grado", 3, set(Curso.Grado.values)),
    ("paralelo", "Paralelo", 4, None),
)
MAX_FILAS = 2000
MAX_XLSX = 5 * 1024 * 1024
MAX_DESCOMPRIMIDO = 25 * 1024 * 1024


def _texto(valor):
    return "" if valor is None else str(valor).strip().upper()


def _etiqueta(valor):
    return "".join(
        caracter for caracter in normalize("NFD", _texto(valor))
        if not ("\u0300" <= caracter <= "\u036f")
    )


def previsualizar_xlsx(archivo, confirmados, contexto=None):
    if contexto is None:
        return _procesar_xlsx(archivo, confirmados, _validar_filas)
    permitidas = set()

    def procesar(metadatos, datos, periodos, resultado):
        grupo = tuple(metadatos[campo] for campo in ('gestion', 'grado', 'paralelo'))
        if grupo != contexto['grupo']:
            return
        permitidas.update(fila[0] for fila in datos)
        _validar_filas(metadatos, datos, periodos, resultado, contexto=contexto)

    resultado = _procesar_xlsx(archivo, confirmados, procesar)
    resultado['resumen_hojas'] = {h: r for h, r in resultado['resumen_hojas'].items() if h in permitidas}
    resultado['incidencias'] = [i for i in resultado['incidencias'] if i[0] in permitidas or i[0] == '—']
    if not permitidas:
        resultado['incidencias'].append(('—', '—', 'No se encontró una hoja compatible con la gestión y el curso seleccionados.'))
    return resultado


def localizar_filas_xlsx(archivo, *, anual=False):
    """Devuelve metadatos, códigos explícitos y notas numéricas por ubicación."""
    ubicaciones = {}

    def registrar(metadatos, datos, periodos, resultado):
        grupo = tuple(metadatos[campo] for campo in ("gestion", "grado", "paralelo"))
        for hoja, fila, codigo, notas in datos:
            numericas = {periodo: nota for periodo, (_, nota) in zip(periodos, notas) if _nota_numerica(nota)}
            ubicaciones[hoja, fila] = (grupo, codigo, numericas)

    resultado = _procesar_xlsx(archivo, {}, registrar, anual_cz=anual)
    if ("—", "—", "No se pudo leer el archivo XLSX.") in resultado["incidencias"]:
        return {}
    return ubicaciones


def _procesar_xlsx(archivo, confirmados, procesar_filas, *, anual_cz=False, pares_cz=False):
    resultado = {"filas": [], "incidencias": [], "por_confirmar": [], "coberturas": [], "resumen_hojas": {}}
    try:
        with ZipFile(archivo) as paquete:
            if sum(item.file_size for item in paquete.infolist()) > MAX_DESCOMPRIMIDO:
                resultado["incidencias"].append(
                    ("—", "—", "El XLSX supera el tamaño descomprimido permitido.")
                )
                return resultado
        with ExitStack() as recursos:
            libros = []
            for datos in (False, True):
                archivo.seek(0)
                libros.append(recursos.enter_context(closing(load_workbook(
                    archivo, read_only=True, data_only=datos, keep_links=False,
                ))))
            _leer_libros(*libros, confirmados, resultado, procesar_filas, anual_cz=anual_cz, pares_cz=pares_cz)
    except (
        BadZipFile, DefusedXmlException, InvalidFileException, KeyError,
        OSError, ParseError, IndexError, TypeError, ValueError, NotImplementedError,
    ):
        resultado["incidencias"].append(("—", "—", "No se pudo leer el archivo XLSX."))
    return resultado


def _leer_libros(libro, cache, confirmados, resultado, procesar_filas, *, anual_cz, pares_cz=False):
    hojas = FORMATOS.keys() & {hoja.title for hoja in libro.worksheets}
    hojas_cz = [hoja for hoja in libro.worksheets if re.match(r"CZ(?:\s|\d|$)", _texto(hoja.title))]
    if len(hojas) == 1:
        nombre = hojas.pop()
        caratula = cache["CARATULA"] if nombre == "BOLETIN" and "CARATULA" in cache else None
        _leer_hoja_clasica(libro[nombre], cache[nombre], confirmados, resultado, caratula, procesar_filas)
    elif hojas or not hojas_cz:
        resultado["incidencias"].append((
            ", ".join(libro.sheetnames) or "—", "—",
            "Se requiere una sola hoja CENTRALIZADOR o BOLETIN, o bien hojas CZ.",
        ))

    grupos_cz = defaultdict(list)
    for hoja in hojas_cz:
        _leer_hoja_cz(hoja, cache[hoja.title], resultado, grupos_cz, anual=anual_cz, pares=pares_cz)
    for (gestion, grado, paralelo), datos in grupos_cz.items():
        procesar_filas(
            {"gestion": gestion, "grado": grado, "paralelo": paralelo},
            datos, ("T1", "Anual") if anual_cz else (("T1","T2") if pares_cz else ("T1",)), resultado,
        )


def _leer_hoja_clasica(hoja, cache, confirmados, resultado, caratula, procesar_filas):
    nombre = hoja.title
    incidencias = resultado["incidencias"]
    anios, columnas = FORMATOS[nombre]
    if not _preparar_hoja(hoja, cache, incidencias):
        return
    es_boletin = nombre == "BOLETIN"
    alto, ancho = (17, 28) if es_boletin else (15, 25)
    filas_cache = cache.iter_rows(max_row=alto, max_col=ancho, values_only=True)
    encabezados = [next(filas_cache, (None,) * ancho) for _ in range(alto)]
    if (_etiqueta(encabezados[0][0]) != "MATEMATICA"
            and (_etiqueta(encabezados[4][25 if es_boletin else 21]) == "MATEMATICA"
                 or _etiqueta(encabezados[alto - 3][1]) == "APELLIDOS Y NOMBRES")):
        _leer_hoja_institucional(
            hoja, cache, encabezados, anios, columnas, resultado, caratula, procesar_filas,
        )
        return
    filas = hoja.iter_rows(max_col=columnas[-1])
    encabezado = [next(filas, ()) for _ in range(5)]
    if any(not fila for fila in encabezado):
        incidencias.append((nombre, 5, "Faltan filas del encabezado."))
        return
    if _etiqueta(encabezado[0][0].value) != "MATEMATICA":
        incidencias.append((nombre, 1, "Se esperaba el título Matemática en A1."))
    for periodo, columna in zip(PERIODOS, columnas):
        if _etiqueta(encabezado[4][columna - 1].value) != _etiqueta(periodo):
            incidencias.append((nombre, 5, f"Encabezado incorrecto para {periodo}."))

    valores = {}
    for campo, etiqueta, numero, opciones in METADATOS:
        rotulo, dato = encabezado[numero - 1][:2]
        valor = _texto(dato.value)
        if (valor or _texto(rotulo.value)) and _etiqueta(rotulo.value) != _etiqueta(etiqueta):
            incidencias.append((nombre, numero, f"Etiqueta incorrecta para {etiqueta}."))
            continue
        if not valor:
            valor = confirmados.get(campo)
            if valor is None:
                resultado["por_confirmar"].append(campo)
                incidencias.append((nombre, numero, f"Falta {etiqueta}. Confirme el dato."))
                continue
        if opciones:
            valor = next((opcion for opcion in opciones if str(opcion) == str(valor)), None)
            valido = valor is not None
        else:
            valido = len(valor) <= Curso._meta.get_field("paralelo").max_length
        if valido:
            valores[campo] = valor
        else:
            incidencias.append((nombre, numero, f"{etiqueta} no válido."))
    if "gestion" in valores and valores["gestion"] not in anios:
        incidencias.append((nombre, 2, "La gestión no corresponde al formato de la hoja."))
    if incidencias:
        return

    encabezado_codigo = _etiqueta(encabezado[4][0].value)
    if encabezado_codigo not in ("", "CODIGO INTERNO"):
        incidencias.append((nombre, 5, "Se esperaba Código interno en A5."))
        return
    if not encabezado_codigo:
        incidencias.append((nombre, 5, "Falta la columna Código interno para vincular inscripciones."))

    datos = _leer_datos(
        nombre, filas, cache, 6, columnas, 1 if encabezado_codigo else None, incidencias,
    )
    if datos is not None:
        resultado["resumen_hojas"][nombre] = dict.fromkeys(("total", "validas", "pendientes", "con_error"), 0)
    if datos:
        procesar_filas(valores, datos, PERIODOS, resultado)


def _leer_hoja_institucional(hoja, cache, encabezados, anios, columnas, resultado, caratula, procesar_filas):
    nombre = hoja.title
    incidencias = resultado["incidencias"]
    desde = len(incidencias)

    def etiqueta(celda):
        fila, columna = coordinate_to_tuple(celda)
        return " ".join(_etiqueta(encabezados[fila - 1][columna - 1]).split())

    if nombre == "BOLETIN":
        gestion = _texto(caratula["F13"].value) if caratula is not None else ""
        ubicacion_gestion = "CARATULA!F13"
        celda_grado, celda_paralelo = "AB7", "AB9"
        esperados = {
            "Z5": {"MATEMATICA"}, "A15": {"N°", "Nº"}, "B15": {"APELLIDOS Y NOMBRES"},
            "J15": ENCABEZADOS_T1_CZ, "N15": {"2DO TRIMESTRE"}, "R15": {"3ER TRIMESTRE"},
            "L16": {"VALORACION CUANTITATIVA"}, "P16": {"VALORACION CUANTITATIVA"},
            "T16": {"VALORACION CUANTITATIVA"}, "W15": {"PROMEDIO ANUAL"}, "W16": {"ANUAL CUANTITATIVO"},
        }
        excluidas = set(range(1, 22)) | {23, 24, 25, 28}
        rango_codigo = "A15:AB17"
    else:
        gestion, ubicacion_gestion = etiqueta("W2"), "W2"
        celda_grado, celda_paralelo = "X7", "X9"
        esperados = {
            "V5": {"MATEMATICA"}, "A13": {"N°", "Nº"}, "B13": {"APELLIDOS Y NOMBRES"},
            "J13": ENCABEZADOS_T1_CZ, "M13": {"2DO TRIMESTRE"}, "P13": {"3ER TRIMESTRE"},
            "L14": {"NOTA"}, "O14": {"NOTA"}, "R14": {"NOTA"},
            "T13": {"PROMEDIO CUANTITATIVO ANUAL"}, "T15": {"ANUAL"},
        }
        excluidas = set(range(1, 19)) | {20, 21, 24}
        rango_codigo = "A13:Y15"
    if gestion not in {str(anio) for anio in anios}:
        incidencias.append((nombre, ubicacion_gestion, "La gestión no corresponde al formato institucional."))
    for celda, opciones in esperados.items():
        if etiqueta(celda) not in opciones:
            incidencias.append((nombre, celda, "Encabezado institucional incorrecto."))
    grado = re.fullmatch(r"([1-6])\s*[º°]", etiqueta(celda_grado))
    paralelo = etiqueta(celda_paralelo)
    if not grado:
        incidencias.append((nombre, celda_grado, "Grado no válido."))
    if not re.fullmatch(r"[A-Z0-9]{1,10}", paralelo):
        incidencias.append((nombre, celda_paralelo, "Paralelo no válido."))
    if len(incidencias) != desde:
        return

    columna_codigo = _columna_codigo(nombre, encabezados[-3:], excluidas, incidencias, rango=rango_codigo)
    inicio = len(encabezados) + 1
    ancho = max(columnas[-1], columna_codigo or 0)
    datos = _leer_datos(
        nombre, hoja.iter_rows(min_row=inicio, max_col=ancho), cache, inicio, columnas,
        columna_codigo, incidencias, con_lista=True,
    )
    if datos is not None:
        resultado["resumen_hojas"][nombre] = dict.fromkeys(("total", "validas", "pendientes", "con_error"), 0)
    if datos:
        metadatos = {"gestion": int(gestion), "grado": int(grado[1]), "paralelo": paralelo}
        procesar_filas(metadatos, datos, PERIODOS, resultado)


def _preparar_hoja(hoja, cache, incidencias):
    if hoja.max_row and hoja.max_row > MAX_FILAS:
        incidencias.append((hoja.title, MAX_FILAS + 1, "Se superó el límite de filas."))
        return False
    hoja.reset_dimensions()
    cache.reset_dimensions()
    return True


def _leer_hoja_cz(hoja, cache, resultado, grupos, *, anual, pares=False):
    nombre = hoja.title
    incidencias = resultado["incidencias"]
    coincidencia = NOMBRE_CZ.fullmatch(_texto(nombre))
    if not coincidencia:
        incidencias.append((nombre, "Nombre de hoja", "Se esperaba un nombre como CZ 4ºA."))
        return
    grado, paralelo = coincidencia.groups()
    if not _preparar_hoja(hoja, cache, incidencias):
        return
    filas_cache = cache.iter_rows(min_row=1, max_row=15, max_col=25, values_only=True)
    encabezados = [next(filas_cache, (None,) * 25) for _ in range(15)]

    desde = len(incidencias)
    gestion = encabezados[1][22]  # W2
    if gestion is None or not _texto(gestion):
        incidencias.append((nombre, "W2", "Falta la gestión o su resultado almacenado."))
    else:
        try:
            if not re.fullmatch(r"[0-9]{4}", _texto(gestion)):
                raise ValidationError("Se esperaba un año de cuatro dígitos.")
            gestion = GestionAcademica._meta.get_field("anio").clean(gestion, None)
        except ValidationError:
            incidencias.append((nombre, "W2", "La gestión no es un año válido."))

    area = _etiqueta(encabezados[4][21])  # V5
    if area != "MATEMATICA":
        motivo = "El área debe ser Matemática." if area else "Falta el área o su resultado almacenado."
        incidencias.append((nombre, "V5", motivo))
    paralelo_celda = _texto(encabezados[8][23])  # X9
    if paralelo_celda != paralelo:
        motivo = (
            "El paralelo contradice el nombre de la hoja."
            if paralelo_celda else "Falta el paralelo o su resultado almacenado."
        )
        incidencias.append((nombre, "X9", motivo))
    trimestre = " ".join(_etiqueta(encabezados[12][9]).split())
    if trimestre not in ENCABEZADOS_T1_CZ or any(encabezados[12][10:12]):
        incidencias.append((nombre, "J13:L13", "Se esperaba el encabezado del primer trimestre."))
    if _etiqueta(encabezados[13][11]) != "NOTA":
        incidencias.append((nombre, "L14", "Se esperaba el subencabezado Nota."))
    if len(incidencias) != desde:
        return

    columnas = (12,)
    if pares:
        if _etiqueta(encabezados[12][12]) not in ("2DO TRIMESTRE","SEGUNDO TRIMESTRE","2º TRIMESTRE","2° TRIMESTRE") or _etiqueta(encabezados[13][14])!="NOTA":
            incidencias.append((nombre,"M13/O14","Verifique encabezado de T2."))
            return
        if encabezados[6][23] and _etiqueta(encabezados[6][23]).rstrip("º° ")!=grado:
            incidencias.append((nombre,"X7","Grado contradictorio."))
            return
        columnas=(12,15)
    if anual:
        if (_etiqueta(encabezados[12][19]) == "PROMEDIO CUANTITATIVO ANUAL"
                and _etiqueta(encabezados[14][19]) == "ANUAL"):
            columnas = (12, 20)
        else:
            incidencias.append((nombre, "T13/T15", "Encabezado anual incorrecto."))
    columna_codigo = _columna_codigo(nombre, encabezados[-3:], set(columnas), incidencias)
    ancho = max(columnas[-1], columna_codigo or 0)
    filas = hoja.iter_rows(min_row=16, max_col=ancho)
    datos = _leer_datos(
        nombre, filas, cache, 16, columnas, columna_codigo, incidencias,
        con_lista=_etiqueta(encabezados[12][1]) == "APELLIDOS Y NOMBRES",
    )
    if datos is not None:
        resultado["resumen_hojas"][nombre] = dict.fromkeys(("total", "validas", "pendientes", "con_error"), 0)
    if datos:
        grupos[gestion, int(grado), paralelo].extend(datos)


def _columna_codigo(nombre, encabezados, excluidas, incidencias, *, rango="A13:Y15"):
    columnas_codigo = {
        columna
        for fila in encabezados
        for columna, valor in enumerate(fila, start=1)
        if columna not in excluidas and _etiqueta(valor) == "CODIGO INTERNO"
    }
    if len(columnas_codigo) == 1:
        return columnas_codigo.pop()
    motivo = (
        "Hay varias columnas Código interno. El vínculo queda pendiente."
        if columnas_codigo else "Falta la columna Código interno para vincular inscripciones."
    )
    incidencias.append((nombre, rango, motivo))


def _es_fila_academica(fila, resultado_cache, codigo, con_lista):
    ordinal = resultado_cache[0]
    tiene_ordinal = type(ordinal) is int and ordinal > 0
    if con_lista:
        # Las filas de plantilla pueden traer un ordinal y un 0 en la columna de identidad.
        identidad = resultado_cache[1]
        return tiene_ordinal and isinstance(identidad, str) and identidad.strip() not in ("", "0")
    # Las hojas simplificadas pueden tener solo código o una nota escrita en L.
    return bool(codigo or tiene_ordinal or type(fila[11].value) in (int, float))


def _leer_datos(
    nombre, filas, cache, primera_fila, columnas, columna_codigo, incidencias, *, con_lista=None,
):
    ancho = max(columnas[-1], columna_codigo or 0)
    filas_cache = cache.iter_rows(min_row=primera_fila, max_col=ancho, values_only=True)
    datos = []
    for numero, fila in enumerate(filas, start=primera_fila):
        if numero > MAX_FILAS:
            incidencias.append((nombre, numero, "Se superó el límite de filas."))
            return
        resultado_cache = next(filas_cache, (None,) * ancho)
        if all(celda.value is None for celda in fila):
            continue
        celda_codigo = fila[columna_codigo - 1] if columna_codigo else None
        codigo = _texto(celda_codigo.value) if celda_codigo and celda_codigo.data_type != "f" else ""
        if con_lista is not None and not _es_fila_academica(fila, resultado_cache, codigo, con_lista):
            continue
        notas = [
            (fila[columna - 1].data_type == "f", resultado_cache[columna - 1])
            for columna in columnas
        ]
        datos.append((nombre, numero, codigo, notas))
    if not datos:
        incidencias.append((nombre, primera_fila, "No se encontraron filas de datos."))
    return datos


def _nota_numerica(nota):
    return type(nota) in (int, float) and isfinite(nota) and 0 <= nota <= 100


def _validar_filas(metadatos, datos, periodos, resultado, contexto=None):
    anio, grado, paralelo = (metadatos[campo] for campo in ("gestion", "grado", "paralelo"))
    codigos = Counter(codigo for _, _, codigo, _ in datos if codigo)
    existe_gestion = bool(codigos) and GestionAcademica.objects.filter(anio=anio).exists()
    existe_curso = bool(codigos) and Curso.objects.filter(grado=grado, paralelo=paralelo).exists()
    inscripciones = contexto['inscripciones'] if contexto is not None else {
        codigo: (grado_inscrito, paralelo_inscrito)
        for codigo, grado_inscrito, paralelo_inscrito in Inscripcion.objects.filter(
            gestion__anio=anio, estudiante__codigo__in=codigos,
        ).values_list("estudiante__codigo", "curso__grado", "curso__paralelo")
    }
    if contexto is not None:
        existe_gestion = True
        existe_curso = True
    incidencias = resultado["incidencias"]
    cobertura = {periodo: Counter() for periodo in periodos}
    disponibilidad_t3 = (
        {"con_t1_t2": 0, "con_t1_t2_t3": 0, "filas_con_t1_t2_numericas": 0, "filas_con_t1_t2_t3_numericas": 0}
        if {"T1", "T2", "T3"}.issubset(periodos) else None
    )
    casos_completos_t3 = []
    filas_sin_codigo = 0
    codigos_con_problemas_de_inscripcion = set()
    for hoja, numero, codigo, notas in datos:
        motivos = []
        if not codigo:
            filas_sin_codigo += 1
            motivos.append("Falta el código interno para vincular la inscripción.")
        else:
            if not existe_gestion:
                motivos.append("La gestión no existe.")
            if not existe_curso:
                motivos.append("El curso del libro no existe.")
            if codigos[codigo] > 1:
                motivos.append("Código interno duplicado en el libro.")
            curso_inscrito = inscripciones.get(codigo)
            if curso_inscrito != (grado, paralelo):
                codigos_con_problemas_de_inscripcion.add(codigo)
                if curso_inscrito is not None:
                    motivos.append(f"El curso difiere de la inscripción ({curso_inscrito[0]} {curso_inscrito[1]}).")
                elif existe_gestion:
                    motivos.append("No existe inscripción para este código en la gestión.")
        incidencias.extend((hoja, numero, motivo) for motivo in motivos)

        estado_vinculo = "Válida"
        if not codigo:
            estado_vinculo = "Sin vínculo con inscripción"
        elif motivos:
            estado_vinculo = "Con incidencias"
        tiene_error = bool(codigo and motivos)
        notas_numericas = {}
        for periodo, (formula, nota) in zip(periodos, notas):
            problema = None
            if nota is None:
                problema = FORMULA_SIN_RESULTADO if formula else CELDA_VACIA
            elif not _nota_numerica(nota):
                problema = VALOR_NO_NUMERICO
            if problema:
                tiene_error = True
                incidencias.append((hoja, numero, f"{periodo}: {problema}."))
                cobertura[periodo][problema] += 1
            else:
                notas_numericas[periodo] = nota
                if not motivos:
                    cobertura[periodo]["utilizables"] += 1
            resultado["filas"].append({
                **metadatos, "hoja": hoja, "numero": numero, "codigo": codigo,
                "periodo": periodo, "nota": nota,
                "estado": problema or estado_vinculo,
            })
        if disponibilidad_t3 is not None and {"T1", "T2"} <= notas_numericas.keys():
            disponibilidad_t3["filas_con_t1_t2_numericas"] += 1
            if "T3" in notas_numericas:
                disponibilidad_t3["filas_con_t1_t2_t3_numericas"] += 1
            if not motivos:
                disponibilidad_t3["con_t1_t2"] += 1
                if "T3" in notas_numericas:
                    casos_completos_t3.append((
                        anio, grado, paralelo, codigo,
                        notas_numericas["T1"], notas_numericas["T2"], notas_numericas["T3"],
                    ))
        resumen = resultado["resumen_hojas"][hoja]
        resumen["total"] += 1
        if tiene_error:
            resumen["con_error"] += 1
        elif not codigo:
            resumen["pendientes"] += 1
        else:
            resumen["validas"] += 1

    if disponibilidad_t3 is not None:
        disponibilidad_t3["con_t1_t2_t3"] = len(casos_completos_t3)
    resultado["coberturas"].append({
        **metadatos,
        "disponibilidad_t3": disponibilidad_t3,
        "casos_completos_t3": casos_completos_t3,
        "codigos": sorted(codigos),
        "filas_sin_codigo": filas_sin_codigo,
        "codigos_duplicados": sum(cantidad > 1 for cantidad in codigos.values()),
        "codigos_con_problemas_de_inscripcion": len(codigos_con_problemas_de_inscripcion),
        "periodos": [
            {
                "periodo": periodo,
                "codigos_unicos": len(codigos),
                "utilizables": conteo["utilizables"],
                "vacias": conteo[CELDA_VACIA],
                "formulas_sin_resultado": conteo[FORMULA_SIN_RESULTADO],
                "no_numericas": conteo[VALOR_NO_NUMERICO],
            }
            for periodo, conteo in cobertura.items()
        ],
    })
