"""Evaluación reproducible, de solo lectura, de los 12 libros delimitados."""
import argparse
from collections import Counter
from pathlib import Path
import json
import re
import sys
from zipfile import ZipFile
from openpyxl import load_workbook
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from aula.cotejo import Cotejo, numero, normal
from aula.analisis import entrenar


def extraer_libros(carpeta):
    datos=[]; cobertura=[]; vistos=set()
    for p in sorted(carpeta.glob('*.xlsx')):
        # La copia de sexto de 2024 entregada carece de metadatos. No forma parte del alcance.
        if '6toa - copia' in p.name.casefold():
            continue
        if p.stat().st_size>5*1024*1024:
            raise ValueError('Libro demasiado grande')
        with ZipFile(p) as z:
            if sum(i.file_size for i in z.infolist())>25*1024*1024:
                raise ValueError('Libro descomprimido demasiado grande')
        w=load_workbook(p,read_only=True,data_only=True,keep_links=False)
        try:
            hojas=set(w.sheetnames)&{'CENTRALIZADOR','BOLETIN'}
            if len(hojas)!=1:
                raise ValueError('Formato ambiguo o desconocido')
            hoja=hojas.pop(); old=hoja=='CENTRALIZADOR'
            h=w[hoja]
            met=list(h.iter_rows(max_row=9,max_col=28,values_only=True))
            y=int(met[1][22]) if old else int(re.search(r'20\d{2}',str(met[1][0])).group())
            g=int(str(met[6][23 if old else 27])[0]); par=met[8][23 if old else 27]
            if g not in (4,5): continue
            if y not in (2024,2025,2026) or par not in ('A','B') or normal(met[4][21 if old else 25])!='MATEMATICA':
                raise ValueError('Metadatos incompatibles')
            if (y,g,par) in vistos: raise ValueError('Dos libros para un grupo')
            vistos.add((y,g,par)); c=Cotejo(w,y,hoja); cuenta=Counter()
            for i,a in enumerate(h.iter_rows(max_col=28,max_row=2000,values_only=True),1):
                if i<(16 if old else 18) or not numero(a[0]) or not isinstance(a[1],str) or not a[1].strip():continue
                cuenta['filas']+=1
                x,av1=c.periodo(i,a,'t1',11); t,av2=c.periodo(i,a,'t2',14 if old else 15)
                if x is None or t is None: continue
                cuenta['pares']+=1
                cuenta['t2_adicionales']+=int(any('ajuste adicional' in av for av in av2))
                datos.append((y,normal(a[1]),x,t))
            cobertura.append(dict(gestion=y,grado=g,paralelo=par,**cuenta))
        finally:w.close()
    if vistos!={(y,g,p) for y in (2024,2025,2026) for g in (4,5) for p in ('A','B')}:
        raise ValueError('Faltan libros del alcance')
    return datos,cobertura


def ejecutar(carpeta):
    datos,cobertura=extraer_libros(carpeta)
    m=entrenar(datos,'NSDLP',2026)
    return {'alcance':'Exploratorio: identidades vinculadas por nombre normalizado, pendientes de confirmación institucional. No autoriza activar el modelo.', 'cobertura':cobertura,'modelo':m}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--libros',type=Path,required=True);p.add_argument('--salida',type=Path,required=True);a=p.parse_args()
    a.salida.write_text(json.dumps(ejecutar(a.libros),indent=2,ensure_ascii=False,allow_nan=False),encoding='utf8')
    print('Informe agregado guardado. No se modificaron los libros.')
