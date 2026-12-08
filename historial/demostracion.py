"""Casos ficticios reproducibles para cuarto, quinto y sexto A/B."""

from decimal import Decimal

from academico.demo_matematica import OPCIONES
from .contenidos import contenidos_grado


CASOS = (
    ('Avance sostenido y fortalezas', 'CONTINUA', 91, 94, 96, 'alto'),
    ('Necesidad de refuerzo', 'CONTINUA', 38, 45, 49, 'bajo'),
    ('Misma nota, fortalezas diferentes', 'CONTINUA', 58, 63, 67, 'mixto_a'),
    ('Misma nota, refuerzos diferentes', 'CONTINUA', 58, 48, 43, 'mixto_b'),
    ('Nuevo sin antecedentes', 'NUEVO', 74, None, None, 'mixto_a'),
    ('Traslado con un año de antecedentes', 'TRASLADO', 63, 68, 70, 'mixto_b'),
    ('Traslado sin T1', 'TRASLADO', None, None, None, 'sin_evaluar'),
    ('Nota cero válida', 'CONTINUA', 0, 35, 42, 'bajo'),
    ('Calificación máxima', 'CONTINUA', 100, 100, 100, 'alto'),
    ('Repitencia y cambio de paralelo', 'CONTINUA', 51, 57, 60, 'mixto_a'),
    ('Nota anual inferior a 51', 'CONTINUA', 50, 48, 49, 'mixto_b'),
    ('Retiro registrado', 'RETIRADO', 65, None, None, 'sin_evaluar'),
)


def datos_curso(grado, paralelo='A'):
    paralelo_previo = 'B' if paralelo == 'A' else 'A'
    actuales, historia, diagnosticos, encuestas = [], [], [], []
    for indice, (caso, situacion, t1, t2, t3, perfil) in enumerate(CASOS, 1):
        codigo = f'DEMO-{grado}{paralelo}-{indice:03d}'
        if paralelo == 'B':
            if indice == 2:
                t1, t2, t3 = 46, 50, 54
            elif indice == 11:
                caso, t1, t2, t3 = 'Recuperación hasta 51 puntos anuales', 43, 51, 59
        anual = round((t1 + t2 + t3) / 3) if None not in (t1, t2, t3) else None
        actuales.append([codigo, 2026, grado, paralelo, situacion, t1, t2, t3, anual,
                         'Unidad educativa ficticia', caso])
        if indice not in (5, 7):
            for anterior in (2024, 2025):
                if indice == 6 and anterior == 2024:
                    continue
                grado_anterior = grado - (2026 - anterior)
                if indice == 10:
                    grado_anterior = grado - 1 if anterior == 2024 else grado
                base = t1 or 0
                if indice in (2, 4, 11):
                    base += 12 if anterior == 2024 else 6
                elif indice in (1, 3, 10):
                    base -= 12 if anterior == 2024 else 6
                notas = [max(0, min(100, base + ajuste)) for ajuste in (-5, -2, 1)]
                if indice == 10 and anterior == 2025:
                    notas = [45, 48, 49]
                elif sum(notas) / 3 < 51:
                    notas[1] = max(notas[1], 80)
                    notas[2] = max(notas[2], 82)
                historia.append([codigo, anterior, grado_anterior,
                                 paralelo_previo if anterior == 2025 else paralelo, 'CONTINUA',
                                 *notas, round(sum(notas) / 3),
                                 'Colegio de origen ficticio' if indice == 6 else 'Unidad educativa ficticia',
                                 'Repitencia ficticia' if indice == 10 and anterior == 2025 else 'Antecedente ficticio'])
        for posicion, contenido in enumerate(contenidos_grado(grado)):
            puntaje = None
            if perfil == 'alto':
                puntaje = 2
            elif perfil == 'bajo':
                puntaje = posicion % 2
            elif perfil == 'mixto_a':
                puntaje = (2, 1, 0)[posicion % 3]
            elif perfil == 'mixto_b':
                puntaje = (0, 2, 1)[posicion % 3]
            diagnosticos.append([codigo, contenido['codigo'], puntaje, 2, 'Puntaje ficticio de demostración'])
        encuestas.append([codigo, OPCIONES['dias_practica'][(indice - 1) % 4],
                          OPCIONES['confianza'][(indice - 1) % 4], OPCIONES['apoyo'][(indice - 1) % 4]])
    return {'grado': grado, 'actuales': actuales, 'historia': historia,
            'diagnosticos': diagnosticos, 'encuestas': encuestas,
            'contenidos': contenidos_grado(grado)}


def decimal_opcional(valor):
    return None if valor is None else Decimal(str(valor))
