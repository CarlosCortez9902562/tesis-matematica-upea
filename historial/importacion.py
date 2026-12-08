"""Importación transaccional con identidad por colegio, estudiante y gestión."""
from decimal import Decimal
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import ZipFile, BadZipFile

from defusedxml.common import DefusedXmlException
from django.core.exceptions import ValidationError
from django.db import transaction
from django.views.decorators.debug import sensitive_variables
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from academico.demo_matematica import decimal_nota
from .models import Alumno, ContextoEstudio, EvaluacionContenido, RegistroAnual, UnidadEducativa
from .contenidos import catalogo_grado
from cuentas.transacciones import reintentar_escritura
from academico.demo_matematica import OPCIONES

CABECERAS = ('Código', 'Gestión', 'Grado', 'Paralelo', 'Situación', 'T1', 'T2', 'T3',
             'Anual', 'Procedencia', 'Observación')
NOTAS = ('t1', 't2', 't3', 'anual')
CAMPOS = ('grado', 'paralelo', 'situacion', *NOTAS, 'procedencia', 'observacion')
ERRORES_XLSX = (BadZipFile, OSError, ValueError, KeyError, ParseError, DefusedXmlException, InvalidFileException)


def estado(registro):
    if registro is None:
        return None
    return {c: str(getattr(registro, c)) if c in NOTAS and getattr(registro, c) is not None
            else getattr(registro, c) for c in CAMPOS}


def combinar(datos, anterior):
    # Las celdas sin nota no borran valores cargados en otra importación.
    return {c: (anterior[c] if anterior and datos[c] is None and c in NOTAS else datos[c])
            for c in CAMPOS}


def entero(valor, minimo, maximo, nombre):
    if isinstance(valor, bool) or not isinstance(valor, (int, float)) or not minimo <= valor <= maximo or int(valor) != valor:
        raise ValueError(f'{nombre}: ingrese un número entero entre {minimo} y {maximo}.')
    return int(valor)


def texto(valor, limite, nombre, obligatorio=False):
    if valor is not None and not isinstance(valor, str):
        raise ValueError(f'{nombre}: ingrese texto, conservando los ceros del código.')
    valor = (valor or '').strip()
    if len(valor) > limite or (obligatorio and not valor):
        raise ValueError(f'{nombre}: campo obligatorio de hasta {limite} caracteres.' if obligatorio
                         else f'{nombre}: máximo {limite} caracteres.')
    return valor


def leer_hoja(hoja, cabeceras, limite):
    """Lee dimensiones reales y conserva el límite en libros sin metadatos."""
    hoja.reset_dimensions()
    iterador = hoja.iter_rows()
    encabezados = tuple(celda.value for celda in next(iterador, ()))
    if (encabezados[:len(cabeceras)] != cabeceras
            or any(valor is not None for valor in encabezados[len(cabeceras):])):
        raise ValidationError(f'Hoja {hoja.title}: conserve los encabezados exactos de la plantilla.')
    for numero, celdas in enumerate(iterador, 2):
        if numero > max(limite + 1, 1501):
            raise ValidationError(f'Hoja {hoja.title}. Se permiten {limite} filas de datos.')
        valores = [celda.value for celda in celdas]
        if all(valor is None for valor in valores):
            continue
        if numero > limite + 1:
            raise ValidationError(f'Hoja {hoja.title}. Se permiten {limite} filas de datos.')
        if any(valor is not None for valor in valores[len(cabeceras):]):
            raise ValidationError(f'Hoja {hoja.title}, fila {numero}: utilice las {len(cabeceras)} columnas del formato.')
        if any(celda.data_type in ('f', 'e') for celda in celdas):
            yield numero, None
            continue
        valores = valores[:len(cabeceras)]
        valores.extend([None] * (len(cabeceras) - len(valores)))
        yield numero, valores


def validar_curso(filas, grado, paralelo, gestion, incidencias):
    actuales = {fila['codigo'] for fila in filas if fila['gestion'] == gestion}
    if not actuales:
        incidencias.append({'fila': 'Curso', 'mensaje': 'Incluya la nómina de estudiantes de la gestión actual.'})
    for fila in filas:
        if fila['gestion'] == gestion:
            datos = fila['datos']
            if datos['grado'] != grado or datos['paralelo'] != paralelo:
                incidencias.append({'fila': fila['numero'], 'mensaje': f"{fila['codigo']}: la planilla es exclusivamente de {grado}.º {paralelo} en {gestion}."})
        elif fila['codigo'] not in actuales:
            incidencias.append({'fila': fila['numero'], 'mensaje': f"{fila['codigo']}: el antecedente requiere su fila en la nómina actual de este curso."})
    return actuales


def estado_evaluacion(evaluacion):
    if evaluacion is None:
        return None
    return {'obtenido': str(evaluacion.obtenido), 'maximo': str(evaluacion.maximo), 'observacion': evaluacion.observacion}


def previsualizar(archivo, colegio, gestion, grado=None, paralelo=None):
    if not archivo.name.lower().endswith('.xlsx') or not 0 < archivo.size <= 5 * 1024**2:
        raise ValidationError('Utilice la plantilla XLSX, de hasta 5 MB.')
    libro = None
    try:
        with ZipFile(archivo) as z:
            if sum(i.file_size for i in z.infolist()) > 25 * 1024**2 or len(z.infolist()) > 500:
                raise ValidationError('El contenido del XLSX excede el límite permitido.')
        archivo.seek(0)
        libro = load_workbook(archivo, read_only=True, data_only=False, keep_links=False)
        if 'Notas' not in libro.sheetnames:
            raise ValidationError('Falta la hoja Notas. Descargue la plantilla.')
        if 'Curso' in libro.sheetnames:
            cabeceras_curso = ('Código del colegio', 'Gestión actual', 'Grado actual', 'Paralelo actual')
            libro['Curso'].reset_dimensions()
            encabezado = tuple(c.value for c in next(libro['Curso'].iter_rows(), ()))
            if len(encabezado) >= 5 and encabezado[4] == 'Código de curso':
                cabeceras_curso += ('Código de curso',)
            datos_curso = list(leer_hoja(libro['Curso'], cabeceras_curso, 1))
            if len(datos_curso) != 1 or datos_curso[0][1] is None:
                raise ValidationError('Complete una única fila de identificación en la hoja Curso.')
            codigo, anio, grado_archivo, paralelo_archivo = datos_curso[0][1][:4]
            if str(codigo).strip() != colegio.codigo or anio != gestion:
                raise ValidationError('El colegio o la gestión de la hoja Curso no coincide con la selección.')
            if grado is None:
                grado = entero(grado_archivo, 1, 6, 'Grado actual')
                paralelo = texto(paralelo_archivo, 10, 'Paralelo actual', True).upper()
            if grado_archivo != grado or str(paralelo_archivo).strip().upper() != paralelo:
                raise ValidationError('La hoja Curso corresponde a otro grado o paralelo. Descargue la planilla para la selección actual.')
            if len(cabeceras_curso) == 5:
                from .models import CursoUnidad
                from cuentas.services import prefijo
                oferta = CursoUnidad.objects.filter(unidad=colegio, gestion__anio=gestion, curso__grado=grado, curso__paralelo=paralelo).first()
                esperado = oferta.codigo if oferta else f'{prefijo(colegio)}{grado}{paralelo}'
                if datos_curso[0][1][4] != esperado:
                    raise ValidationError('El Código de curso no coincide con el grupo seleccionado.')
        existentes = {(r.alumno.codigo, r.gestion): r for r in RegistroAnual.objects.filter(
            alumno__colegio=colegio, gestion__range=(gestion-2, gestion),
        ).select_related('alumno')}
        filas, incidencias, vistos = [], [], set()
        hojas = ['Notas', 'Historial'] if 'Historial' in libro.sheetnames else ['Notas']
        for nombre_hoja in hojas:
            for numero, valores in leer_hoja(libro[nombre_hoja], CABECERAS, 1500):
                ubicacion = f'{nombre_hoja} {numero}'
                try:
                    if valores is None:
                        raise ValueError('No se admiten fórmulas ni errores de Excel. Transcriba los valores.')
                    codigo = texto(valores[0], 30, 'Código', True).upper()
                    anio = entero(valores[1], gestion-2, gestion, 'Gestión')
                    if len(hojas) == 2 and ((nombre_hoja == 'Notas' and anio != gestion) or (nombre_hoja == 'Historial' and anio == gestion)):
                        raise ValueError('Notas contiene la gestión actual; Historial contiene las dos gestiones anteriores.')
                    grado_fila = entero(valores[2], 1, 6, 'Grado')
                    paralelo_fila = texto(valores[3], 10, 'Paralelo', True).upper()
                    situacion = texto(valores[4], 10, 'Situación', True).upper()
                    if situacion not in dict(RegistroAnual.SITUACIONES):
                        raise ValueError('Situación: use CONTINUA, NUEVO, TRASLADO o RETIRADO.')
                    clave = (codigo, anio)
                    if clave in vistos:
                        raise ValueError(f'{codigo} tiene más de una fila en la gestión {anio}.')
                    vistos.add(clave)
                    datos = {'grado': grado_fila, 'paralelo': paralelo_fila, 'situacion': situacion,
                             **dict(zip(NOTAS, map(decimal_nota, valores[5:9]))),
                             'procedencia': texto(valores[9], 180, 'Procedencia'),
                             'observacion': texto(valores[10], 300, 'Observación')}
                    anterior = estado(existentes.get(clave))
                    if anio == gestion and grado is not None and anterior and (
                        anterior['grado'] != grado_fila or anterior['paralelo'] != paralelo_fila
                    ):
                        raise ValueError('El estudiante ya está inscrito en otro curso de esta gestión. Usa el cambio de inscripción autorizado.')
                    final = combinar(datos, anterior)
                    filas.append({'numero': ubicacion, 'codigo': codigo, 'gestion': anio,
                                  'datos': final, 'anterior': anterior,
                                  'accion': 'Sin cambios' if anterior == final else ('Actualizar' if anterior else 'Crear')})
                except ValueError as error:
                    incidencias.append({'fila': ubicacion, 'mensaje': str(error)})
        if not filas and not incidencias:
            raise ValidationError('La hoja Notas está vacía. Complete sus filas o copie el ejemplo para una prueba ficticia.')
        actuales = {fila['codigo'] for fila in filas if fila['gestion'] == gestion}
        if grado is not None and paralelo is not None:
            actuales = validar_curso(filas, grado, paralelo, gestion, incidencias)
        diagnosticos, encuestas = leer_complementos(libro, colegio, gestion, grado, actuales, incidencias)
        return {'colegio_id': colegio.pk, 'gestion': gestion, 'filas': filas,
                'incidencias': incidencias, 'archivo': Path(archivo.name).name[:255],
                'diagnosticos': diagnosticos, 'encuestas': encuestas}
    except ERRORES_XLSX as error:
        raise ValidationError('No fue posible leer el XLSX. Descargue la plantilla y revise el archivo.') from error
    finally:
        if libro:
            libro.close()


def leer_complementos(libro, colegio, gestion, grado, actuales, incidencias):
    diagnosticos, encuestas = [], []
    if 'Diagnostico' in libro.sheetnames:
        catalogo = catalogo_grado(grado)
        anteriores = {(e.registro.alumno.codigo, e.contenido): e for e in EvaluacionContenido.objects.filter(
            registro__alumno__colegio=colegio, registro__gestion=gestion,
        ).select_related('registro__alumno')}
        vistos = set()
        cabeceras = ('Código', 'Contenido', 'Puntaje obtenido', 'Puntaje máximo', 'Observación')
        for numero, valores in leer_hoja(libro['Diagnostico'], cabeceras, 15000):
            try:
                if valores is None:
                    raise ValueError('Transcriba puntajes sin fórmulas.')
                codigo = texto(valores[0], 30, 'Código', True).upper()
                contenido = texto(valores[1], 20, 'Contenido', True).upper()
                clave = codigo, contenido
                if codigo not in actuales or contenido not in catalogo:
                    raise ValueError('El diagnóstico requiere un estudiante de la nómina actual y un contenido del grado elegido.')
                if clave in vistos:
                    raise ValueError('Diagnóstico duplicado para el estudiante y contenido.')
                vistos.add(clave)
                if valores[2] in (None, ''):
                    continue
                obtenido = decimal_nota(valores[2])
                maximo = decimal_nota(valores[3])
                if maximo is None or Decimal(maximo) <= 0 or Decimal(obtenido) > Decimal(maximo):
                    raise ValueError('Puntaje obtenido entre 0 y el máximo; el máximo debe ser mayor que cero y hasta 100.')
                datos = {'obtenido': obtenido, 'maximo': maximo, 'observacion': texto(valores[4], 300, 'Observación')}
                diagnosticos.append({'codigo': codigo, 'contenido': contenido, 'datos': datos,
                                     'anterior': estado_evaluacion(anteriores.get(clave))})
            except ValueError as error:
                incidencias.append({'fila': f'Diagnostico {numero}', 'mensaje': str(error)})
    if 'Encuesta' in libro.sheetnames:
        anteriores = {c.registro.alumno.codigo: c for c in ContextoEstudio.objects.filter(
            registro__alumno__colegio=colegio, registro__gestion=gestion,
        ).select_related('registro__alumno')}
        vistos = set()
        for numero, valores in leer_hoja(libro['Encuesta'], ('Código', 'Días de práctica', 'Confianza', 'Apoyo'), 1500):
            try:
                if valores is None:
                    raise ValueError('La encuesta debe contener valores sin fórmulas.')
                codigo = texto(valores[0], 30, 'Código', True).upper()
                if codigo not in actuales or codigo in vistos:
                    raise ValueError('Use una sola fila por estudiante de la nómina actual.')
                vistos.add(codigo)
                anterior = anteriores.get(codigo)
                antes = {campo: getattr(anterior, campo) for campo in OPCIONES} if anterior else None
                datos = {}
                for campo, valor in zip(OPCIONES, valores[1:]):
                    valor = texto(valor, 30, campo)
                    if valor and valor not in OPCIONES[campo]:
                        raise ValueError(f'Opción de encuesta inválida para {campo}. Consulte Instrucciones.')
                    datos[campo] = valor or (antes[campo] if antes else '')
                if any(datos.values()):
                    encuestas.append({'codigo': codigo, 'datos': datos, 'anterior': antes})
            except ValueError as error:
                incidencias.append({'fila': f'Encuesta {numero}', 'mensaje': str(error)})
    return diagnosticos, encuestas


@reintentar_escritura
@transaction.atomic
@sensitive_variables()
def confirmar(previa, usuario=None, entregas=None):
    if entregas is not None:
        entregas.clear()
    if previa['incidencias'] or not previa['filas']:
        raise ValidationError('Corrija las incidencias y genere otra vista previa.')
    # Serializa las confirmaciones del mismo colegio en bases con bloqueo de filas.
    UnidadEducativa.objects.select_for_update().get(pk=previa['colegio_id'])
    if usuario is not None:
        from django.contrib.auth import get_user_model
        from cuentas.acceso import comprobar_curso
        usuario = get_user_model().objects.get(pk=usuario.pk)
        unidad = UnidadEducativa.objects.get(pk=previa['colegio_id'])
        if not usuario.is_active:
            from django.core.exceptions import PermissionDenied
            raise PermissionDenied
        comprobar_curso(usuario, unidad, previa['gestion'], previa['grado'], previa['paralelo'])
    conteos = {'creados': 0, 'actualizados': 0, 'iguales': 0}
    for fila in previa['filas']:
        alumno, _ = Alumno.objects.get_or_create(colegio_id=previa['colegio_id'], codigo=fila['codigo'])
        registro = RegistroAnual.objects.select_for_update().filter(alumno=alumno, gestion=fila['gestion']).first()
        actual = estado(registro)
        if actual == fila['datos']:
            conteos['iguales'] += 1
            continue
        if actual != fila['anterior']:
            raise ValidationError('Los datos cambiaron desde la vista previa. Revise de nuevo el archivo.')
        conteos['actualizados' if registro else 'creados'] += 1
        registro = registro or RegistroAnual(alumno=alumno, gestion=fila['gestion'])
        for campo, valor in fila['datos'].items():
            setattr(registro, campo, valor)
        registro.archivo_origen = previa['archivo']
        registro.full_clean()
        registro.save()
    confirmar_complementos(previa)
    if usuario is not None:
        from cuentas.acceso import perfil
        if perfil(usuario) in ('ADMIN', 'DIRECTOR', 'DOCENTE'):
            from cuentas.services import crear_persona
            for fila in previa['filas']:
                if fila['gestion'] != previa['gestion']:
                    continue
                registro = RegistroAnual.objects.select_related('curso_unidad').get(
                    alumno__colegio_id=previa['colegio_id'], alumno__codigo=fila['codigo'], gestion=fila['gestion'],
                )
                cuenta, entrega = crear_persona(usuario, unidad, 'ESTUDIANTE', codigo=fila['codigo'], curso=registro.curso_unidad)
                if entrega and entregas is not None:
                    entregas.append(entrega)
    return conteos


def confirmar_complementos(previa):
    for fila in previa.get('diagnosticos', []):
        registro = RegistroAnual.objects.get(alumno__colegio_id=previa['colegio_id'], alumno__codigo=fila['codigo'], gestion=previa['gestion'])
        evaluacion = EvaluacionContenido.objects.select_for_update().filter(registro=registro, contenido=fila['contenido']).first()
        actual = estado_evaluacion(evaluacion)
        if actual == fila['datos']:
            continue
        if actual != fila['anterior']:
            raise ValidationError('El diagnóstico cambió desde la vista previa. Revise de nuevo el archivo.')
        evaluacion = evaluacion or EvaluacionContenido(registro=registro, contenido=fila['contenido'])
        for campo, valor in fila['datos'].items():
            setattr(evaluacion, campo, valor)
        evaluacion.full_clean()
        evaluacion.save()
    for fila in previa.get('encuestas', []):
        registro = RegistroAnual.objects.get(alumno__colegio_id=previa['colegio_id'], alumno__codigo=fila['codigo'], gestion=previa['gestion'])
        contexto = ContextoEstudio.objects.select_for_update().filter(registro=registro).first()
        actual = {campo: getattr(contexto, campo) for campo in OPCIONES} if contexto else None
        if actual == fila['datos']:
            continue
        if actual != fila['anterior']:
            raise ValidationError('La encuesta cambió desde la vista previa. Revise de nuevo el archivo.')
        contexto = contexto or ContextoEstudio(registro=registro)
        for campo, valor in fila['datos'].items():
            setattr(contexto, campo, valor)
        contexto.full_clean()
        contexto.save()


def entradas_t1(registro):
    """Contrato de datos para un modelo futuro. Excluye resultados posteriores al corte."""
    historia = list(RegistroAnual.objects.filter(
        alumno=registro.alumno, gestion__range=(registro.gestion-2, registro.gestion-1),
    ).order_by('gestion'))
    return {'t1_actual': float(registro.t1) if registro.t1 is not None else None,
            'historial': [{'gestion': r.gestion, 'grado': r.grado,
                          **{c: float(getattr(r, c)) if getattr(r, c) is not None else None for c in NOTAS}}
                         for r in historia]}
