from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.management import call_command, CommandError
from django.test import TestCase

from .models import Alumno, RegistroAnual, UnidadEducativa
from .presentacion import modelo_para, fila_tablero


class PrediccionInstitucionalTests(TestCase):
    def test_requiere_ambas_clases_y_solo_predice_despues_de_la_evaluacion(self):
        unidad = UnidadEducativa.objects.create(codigo='PRUEBA', nombre='Prueba aislada')
        for gestion in (2024, 2025):
            for i in range(2):
                alumno = Alumno.objects.create(colegio=unidad, codigo=f'{gestion}-{i}')
                RegistroAnual.objects.create(alumno=alumno, gestion=gestion, grado=4,
                    paralelo='A', situacion='CONTINUA', t1=40 + i*40, anual=80)
        with TemporaryDirectory() as d:
            with patch('historial.prediccion_institucional.directorio_modelos', return_value=Path(d)), \
                 patch('historial.management.commands.evaluar_modelo_anual_ue.directorio_modelos', return_value=Path(d)):
                argumentos = dict(entrenamiento=2024, evaluacion=2025, corte_alerta=0.2,
                                  publicar=True, stdout=StringIO())
                with self.assertRaises(CommandError):
                    call_command('evaluar_modelo_anual_ue', unidad.codigo, **argumentos)
                self.assertIsNone(modelo_para(unidad, 2026, 4, 'A'))
                RegistroAnual.objects.filter(alumno__colegio=unidad, t1=40).update(anual=45)
                call_command('evaluar_modelo_anual_ue', unidad.codigo, **argumentos)
                modelo = modelo_para(unidad, 2026, 4, 'A')
                self.assertFalse(modelo['datos_ficticios'])
                self.assertIsNone(modelo_para(unidad, 2025, 4, 'A'))
                self.assertIsNone(modelo_para(unidad, 2026, 3, 'A'))
                registro = RegistroAnual.objects.filter(alumno__colegio=unidad, t1=40).first()
                self.assertGreater(fila_tablero(registro, [], modelo)['riesgo'], 0)
