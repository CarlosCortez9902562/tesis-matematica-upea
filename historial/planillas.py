"""Personalización de las plantillas de curso preconstruidas."""

from io import BytesIO
from pathlib import Path

from openpyxl import load_workbook


PLANTILLAS = Path(__file__).parent / 'plantillas'


def planilla_curso(colegio, gestion, grado, paralelo, ejemplo=False):
    if ejemplo:
        ruta = PLANTILLAS / f'Curso_{grado}A_2026_FICTICIO.xlsx'
    else:
        ruta = PLANTILLAS / f'Plantilla_curso_{grado}.xlsx'
    if not ruta.exists():
        ruta = PLANTILLAS / 'Plantilla_curso_4.xlsx'
    libro = load_workbook(ruta)
    if ejemplo and paralelo == 'B':
        from .demostracion import datos_curso
        datos = datos_curso(grado, paralelo)
        for hoja, grupo in [('Notas', 'actuales'), ('Historial', 'historia'),
                            ('Diagnostico', 'diagnosticos'), ('Encuesta', 'encuestas')]:
            for numero, valores in enumerate(datos[grupo], 2):
                for col, dato in enumerate(valores, 1):
                    libro[hoja].cell(numero, col).value = dato
    for columna, valor in enumerate((colegio.codigo, gestion, grado, paralelo), 1):
        libro['Curso'].cell(2, columna, valor)
    from cuentas.services import prefijo
    from .models import CursoUnidad
    oferta = CursoUnidad.objects.filter(unidad=colegio, gestion__anio=gestion, curso__grado=grado, curso__paralelo=paralelo).first()
    libro['Curso']['E1'] = 'Código de curso'
    libro['Curso']['E2'] = oferta.codigo if oferta else f'{prefijo(colegio)}{grado}{paralelo}'
    libro['Curso'].column_dimensions['E'].width = 28
    if grado not in (4, 5, 6):
        for fila in libro['Instrumento'].iter_rows(min_row=2):
            for celda in fila:
                celda.value = None
        for fila in libro['Instrucciones']:
            if fila[0].value == 'Contenidos':
                fila[1].value = 'Catálogo de contenidos del grado pendiente de suministro y revisión docente.'
    libro['Instrucciones']['B2'] = (
        f'Este archivo reúne toda la nómina de {grado}.º {paralelo} de {gestion}. '
        'Un archivo por curso y paralelo.'
    )
    salida = BytesIO()
    libro.save(salida)
    libro.close()
    return salida.getvalue()
