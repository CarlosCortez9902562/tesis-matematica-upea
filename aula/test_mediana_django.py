"""Pruebas de integración para ejecutar con config.aula_test."""
import unittest
from django.apps import apps
if not apps.is_installed('aula'):
    raise unittest.SkipTest('Usar config.aula_test')
import json
from pathlib import Path
from django.conf import settings
from django.core.management import call_command
from django.test import TestCase
from aula.models import Pronostico, Version
from aula.ordinal import decidir, huella, NIVELES
from aula.servicios import activar, estimar
from historial.models import UnidadEducativa, RegistroAnual
from cuentas.models import Usuario

class IntegracionMediana(TestCase):
    def test_demo_nivel_y_version(self):
        call_command('iniciar_aula',verbosity=0)
        v=Version.objects.get(activa=True)
        self.assertEqual(v.datos['decision'],'mediana')
        self.assertTrue(Pronostico.objects.filter(version=v).exists())
        for p in Pronostico.objects.filter(version=v):
            self.assertEqual(p.nivel,NIVELES[decidir(p.probabilidades,'mediana')])
        p=Pronostico.objects.filter(version=v).first()
        r=p.registro
        pro=r.proyecciones.get(version=v,destino='t2')
        self.assertEqual(pro.probabilidades,p.probabilidades)
        n=Pronostico.objects.count()
        estimar(r)
        self.assertEqual(Pronostico.objects.count(),n)
    def test_no_activa_exploratorio(self):
        u=UnidadEducativa.objects.create(codigo='TEST',nombre='Ficticia de prueba')
        admin=Usuario.objects.create(username='admin',perfil='ADMIN',unidad=u)
        datos=json.loads((Path(settings.BASE_DIR)/'aula'/'modelo_mediana_2027.json').read_text())
        datos.update(unidad='TEST',ficticio=False,evaluacion_exploratoria=True)
        v=Version.objects.create(unidad=u,datos=datos,huella=huella(datos))
        with self.assertRaises(ValueError): activar(v,admin)
        v.refresh_from_db();self.assertFalse(v.activa)
    def test_conserva_ordinal_anterior(self):
        call_command('iniciar_aula',verbosity=0)
        nueva=Version.objects.get(activa=True);u=nueva.unidad
        admin=Usuario.objects.get(username='admin')
        datos=json.loads((Path(settings.BASE_DIR)/'aula'/'modelo_2027.json').read_text())
        anterior=Version.objects.create(unidad=u,datos=datos,huella=huella(datos))
        activar(anterior,admin)
        prev=list(Pronostico.objects.filter(version=anterior).values_list('pk','nivel'))
        self.assertTrue(prev)
        activar(nueva,admin)
        self.assertEqual(prev,list(Pronostico.objects.filter(version=anterior).values_list('pk','nivel')))
