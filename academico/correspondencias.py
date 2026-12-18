import csv
import re
from collections import Counter, defaultdict

from .importacion_matematica import MAX_XLSX, localizar_filas_xlsx
from .models import Estudiante


COLUMNAS = (
    "Archivo", "Hoja", "Fila de origen", "Gestión", "Grado", "Paralelo",
    "Código propuesto", "Estado de verificación",
)
CONTEOS = (
    "total", "listas", "pendientes", "codigos_repetidos", "asignaciones_contradictorias",
    "referencias_incorrectas", "datos_invalidos", "listas_con_codigo_en_otra_gestion",
)
ESTADOS_VERIFICADOS = {"verificada", "verificado"}


def validar_correspondencias(tabla):
    grupos, _ = clasificar_correspondencias([tabla])
    return grupos


def _leer_tabla(tabla):
    with tabla.open(encoding="utf-8-sig", newline="") as entrada:
        lector = csv.DictReader(entrada, delimiter=";", strict=True)
        if len(lector.fieldnames or ()) != len(COLUMNAS) or set(lector.fieldnames) != set(COLUMNAS):
            raise ValueError("La tabla debe contener estas columnas: " + ", ".join(COLUMNAS))
        for fila in lector:
            if None in fila or None in fila.values():
                raise ValueError(f"La fila {lector.line_num} de la tabla tiene un número incorrecto de columnas.")
            yield tuple(fila[campo].strip() for campo in COLUMNAS)


def clasificar_correspondencias(tablas, *, anual=False):
    libros = {}
    grupos = defaultdict(Counter)
    por_codigo = defaultdict(list)
    por_ubicacion = defaultdict(list)
    candidatas = []
    contradictorias = set()
    limite_codigo = Estudiante._meta.get_field("codigo").max_length

    for tabla in tablas:
        for archivo, hoja, origen, gestion, grado, paralelo, codigo, estado in _leer_tabla(tabla):
            paralelo = paralelo.upper()
            grupo_valido = (
                re.fullmatch(r"[0-9]{4}", gestion) and re.fullmatch(r"[1-6]", grado)
                and re.fullmatch(r"[A-Z0-9]{1,10}", paralelo)
            )
            grupo = (gestion, grado, paralelo) if grupo_valido else ("—", "—", "—")
            conteo = grupos[grupo]
            conteo["total"] += 1
            estado, codigo = estado.casefold(), codigo.upper()
            verificada = estado in ESTADOS_VERIFICADOS
            pendiente = estado == "pendiente"
            conteo["pendientes"] += pendiente
            invalida = (not verificada and not pendiente) or (
                len(codigo) > limite_codigo or (verificada and not codigo)
            )
            conteo["datos_invalidos"] += invalida

            try:
                if not grupo_valido or not archivo or not hoja:
                    raise ValueError
                origen = int(origen)
                clave_grupo = (int(gestion), int(grado), paralelo)
                ruta = (tabla.parent / archivo).resolve()
            except (OSError, RuntimeError, ValueError):
                conteo["referencias_incorrectas"] += 1
                continue
            if ruta not in libros:
                libros[ruta] = _leer_ubicaciones(ruta, anual=anual)
            ubicacion = (hoja, origen)
            dato = libros[ruta].get(ubicacion)
            if dato is None or dato[0] != clave_grupo:
                conteo["referencias_incorrectas"] += 1
                continue
            if anual and not 0 <= dato[2].get("Anual", -1) <= 100:
                conteo["sin_etiqueta"] += 1
            if invalida or not codigo:
                continue

            referencia = (ruta, hoja, origen)
            indice = len(candidatas)
            candidatas.append((grupo, clave_grupo[0], codigo, verificada, dato[2]))
            por_codigo[clave_grupo[0], codigo].append(indice)
            por_ubicacion[referencia].append((indice, codigo))
            if dato[1] and dato[1] != codigo:
                contradictorias.add(indice)

    repetidas = {i for indices in por_codigo.values() if len(indices) > 1 for i in indices}
    for asignaciones in por_ubicacion.values():
        if len({codigo for _, codigo in asignaciones}) > 1:
            contradictorias.update(i for i, _ in asignaciones)
    listas = []
    gestiones_por_codigo = defaultdict(set)
    for i, (grupo, gestion, codigo, verificada, notas) in enumerate(candidatas):
        grupos[grupo]["codigos_repetidos"] += i in repetidas
        grupos[grupo]["asignaciones_contradictorias"] += i in contradictorias
        if verificada:
            if i in repetidas or i in contradictorias:
                grupos[grupo]["verificadas_con_conflicto"] += 1
            else:
                listas.append((grupo, codigo, notas))
                gestiones_por_codigo[codigo].add(gestion)
    for grupo, codigo, _ in listas:
        grupos[grupo]["listas"] += 1
        grupos[grupo]["listas_con_codigo_en_otra_gestion"] += len(gestiones_por_codigo[codigo]) > 1
    return grupos, listas


def _leer_ubicaciones(ruta, *, anual):
    if ruta.suffix.lower() != ".xlsx":
        return {}
    try:
        if ruta.stat().st_size <= MAX_XLSX:
            with ruta.open("rb") as archivo:
                return localizar_filas_xlsx(archivo, anual=anual)
    except OSError:
        pass
    return {}
