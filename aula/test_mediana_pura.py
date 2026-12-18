import unittest
from types import SimpleNamespace
from copy import deepcopy
from aula.ordinal import decidir, huella, valido
from aula.cotejo import Cotejo

class Mediana(unittest.TestCase):
    def test_diferente_moda(self):
        p=[.15,.25,.26,.34]
        self.assertEqual(decidir(p,'argmax'),3)
        self.assertEqual(decidir(p,'mediana'),2)
        errores=[sum(p[j]*abs(j-i) for j in range(4)) for i in range(4)]
        self.assertEqual(errores[2],min(errores))
    def test_empate(self):
        self.assertEqual(decidir([.5,0,0,.5],'mediana'),0)
    def test_invalida(self):
        for p in ([.1,.2,.3,.1],[.5,.5,-.1,.1],[float('nan'),0,0,1]):
            with self.assertRaises(ValueError): decidir(p,'mediana')
        with self.assertRaises(ValueError): decidir([.25]*4,'otra')
    def test_versiones(self):
        import json
        from pathlib import Path
        for file in ('modelo_2027.json','modelo_mediana_2027.json'):
            m=json.loads(Path(__file__).with_name(file).read_text())
            v=SimpleNamespace(datos=m,huella=huella(m),unidad=SimpleNamespace(codigo='MUESTRA',es_demostracion=True))
            self.assertTrue(valido(v))
            v.datos=deepcopy(m);v.datos['decision']='mediana' if m['decision']=='argmax' else 'argmax';v.huella=huella(v.datos)
            self.assertFalse(valido(v))

class CotejoNotas(unittest.TestCase):
    def preparar(self, final=70, extra=5, etiqueta='DA', nombre='CASO FICTICIO UNO'):
        c=Cotejo.__new__(Cotejo);c.gestion=2025;c.old=False;c.new=True;c.disponible=True
        a=[None]*28;a[0]=1;a[1]='CASO FICTICIO UNO';a[13:17]=[60,5,70,etiqueta]
        s=[None]*45;s[0]=1;s[1]=nombre;s[37]=60;s[40]=5;s[41:45]=[65,extra,0,final]
        f=[None]*2;f[1]=a[1]
        c.registros=[[None]*16+[s] for _ in range(3)];c.filiacion=[None]*8+[f]
        return c,a
    def test_adicionales_y_categoria(self):
        c,a=self.preparar();x,av=c.periodo(18,a,'t2',15);self.assertEqual(x,70);self.assertEqual(len(av),2)
    def test_no_reconstruye_nota(self):
        c,a=self.preparar(final=71);self.assertIsNone(c.periodo(18,a,'t2',15)[0])
        c,a=self.preparar(extra=3);self.assertIsNone(c.periodo(18,a,'t2',15)[0])
    def test_identidad(self):
        c,a=self.preparar(nombre='OTRO');self.assertIsNone(c.periodo(18,a,'t2',15)[0])
    def test_ausencia(self):
        c,a=self.preparar();a[15]=None;self.assertIsNone(c.periodo(18,a,'t2',15)[0])
    def test_cero(self):
        c,a=self.preparar(final=0,extra=0,etiqueta='ED');a[13:16]=[0,0,0];s=c.registros[1][16];s[37]=s[40]=s[41]=0;self.assertEqual(c.periodo(18,a,'t2',15),(0,[]))
