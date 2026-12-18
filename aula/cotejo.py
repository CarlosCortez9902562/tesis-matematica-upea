"""Cotejo conservador de planillas institucionales, sin escribir en el XLSX."""
import math
import unicodedata
from .ordinal import clase, NIVELES


def normal(s):
    return ' '.join(''.join(c for c in unicodedata.normalize('NFD', str(s).upper())
                            if not unicodedata.combining(c)).split())


def numero(x):
    return type(x) in (int, float) and math.isfinite(x) and 0 <= x <= 100


def suma(xs, permitir_vacio=False):
    if not all(numero(x) or (permitir_vacio and x is None) for x in xs):
        return None
    return sum(x or 0 for x in xs)


def igual(a, b):
    return a is not None and b is not None and abs(a-b) <= .001


class Cotejo:
    def __init__(self, libro, gestion, hoja):
        self.gestion = gestion
        self.hoja = hoja
        self.old = gestion == 2024 and hoja == 'CENTRALIZADOR'
        self.new = gestion in (2025, 2026) and hoja == 'BOLETIN'
        nombres = [f'{"REGISTRO" if self.old else "REG"} {i}TRIM' for i in (1,2,3)]
        self.disponible = (self.old or self.new) and all(n in libro.sheetnames for n in [*nombres, 'FILIACION'])
        if self.disponible:
            self.registros = [list(libro[n].iter_rows(min_row=1,max_row=2000,max_col=45,values_only=True)) for n in nombres]
            self.filiacion = list(libro['FILIACION'].iter_rows(min_row=1,max_row=2000,max_col=2,values_only=True))

    def periodo(self, fila, a, k, j):
        """Retorna (nota corroborada o None, incidencias). Índices de columna base cero."""
        x = a[j]
        if not numero(x):
            return None, [f'{k} ausente o inválida']
        if not self.disponible:
            return None, [f'{k} sin registro trimestral corroborable']
        start, offset = (16, 3) if self.old else (18, -1)
        if fila < start:
            return None, [f'{k} fila no institucional']
        s = self.registros[int(k[1])-1][fila+offset-1]
        f = self.filiacion[fila-start+8]
        if not a[1] or normal(a[1]) != normal(s[1]) or normal(a[1]) != normal(f[1]) or a[0] != s[0]:
            return None, [f'{k} identidad o lista no coincide']
        final, basecols, parts = ((44, (42,43), (42,43)) if self.old else
                                  (44, (37,40), (41,42,43)) if self.gestion==2025 else
                                  (40, (34,36), (37,38,39)))
        base = suma(a[j-2:j], True)
        regbase = suma([s[c] for c in basecols], True)
        total = suma([s[c] for c in parts], True)
        if not (numero(s[final]) and igual(x,s[final]) and igual(base,regbase) and igual(total,x)):
            return None, [f'{k} componentes o total no corroborados']
        avisos=[]
        if not igual(base,x):
            if self.old:
                return None,[f'{k} componentes no coinciden']
            avisos.append(f'{k} ajuste adicional corroborado; requiere autorización institucional')
        if self.new and a[j+1] != NIVELES[clase(x)]:
            avisos.append(f'{k} etiqueta original {a[j+1]!s}; derivada {NIVELES[clase(x)]}')
        return x, avisos
