"""Recupera notas faltantes de fuentes ya vinculadas, con confirmación explícita."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from aula.models import Fuente, Cambio
from aula.ordinal import nota
from aula.management.commands.cargar_archivo import extraer, normal
from cuentas.models import Usuario
from historial.models import RegistroAnual


class Command(BaseCommand):
    help = 'Coteja libros históricos con su huella y fila originales. Previsualiza por defecto.'

    def add_arguments(self, p):
        p.add_argument('libros', type=Path)
        p.add_argument('--unidad', default='NSDLP')
        p.add_argument('--aplicar', action='store_true')
        p.add_argument('--datos-verificados', action='store_true')
        p.add_argument('--administrador')

    @transaction.atomic
    def handle(self, libros, unidad, aplicar, datos_verificados, administrador, **kw):
        if settings.SETTINGS_MODULE != 'config.privada':
            raise CommandError('Solo en base privada.')
        actor = None
        if aplicar:
            actor = Usuario.objects.filter(username=administrador, is_active=True, is_superuser=True).first()
            if not datos_verificados or not actor:
                raise CommandError('Requiere administrador general y --datos-verificados tras cotejo y autorización institucional.')
        if not libros.is_dir():
            raise CommandError('Carpeta de libros inexistente.')
        conteos=Counter(); vistos=set()
        for p in sorted(libros.glob('*.xlsx')):
            digest=sha256(p.read_bytes()).hexdigest()
            if digest in vistos: continue
            vistos.add(digest)
            fuentes={f.fila:f for f in Fuente.objects.filter(huella=digest, registro__alumno__colegio__codigo=unidad, registro__alumno__colegio__es_demostracion=False).select_related('registro')}
            if not fuentes:
                conteos['libros_sin_fuente']+=1
                continue
            for fila in extraer(p, autorizar_adicionales=True):
                f=fuentes.get(fila['fila'])
                if not f or not fila['matricula'] or normal(f.nombre)!=fila['id']:
                    conteos['identidad_pendiente']+=1
                    continue
                r=RegistroAnual.objects.select_for_update().get(pk=f.registro_id)
                if (r.gestion,r.grado,r.paralelo)!=(fila['anio'],fila['grado'],fila['paralelo']) or r.situacion=='RETIRADO' or (fila['codigo'] and fila['codigo']!=r.alumno.codigo):
                    conteos['identidad_pendiente']+=1
                    continue
                antes=[nota(x) if x is not None else None for x in (r.t1,r.t2,r.t3,r.anual)]
                despues=antes.copy()
                # No se sustituyen notas ya registradas ni se recalcula el cierre anual.
                for i,k in enumerate(('t1','t2')):
                    if k not in fila['datos']: continue
                    x=fila['datos'][k]
                    if antes[i] is None:
                        despues[i]=x
                        conteos[k+'_recuperable']+=1
                    elif antes[i]!=x:
                        conteos[k+'_conflicto_no_modificado']+=1
                if antes==despues: continue
                if aplicar:
                    r.t1,r.t2=despues[:2]
                    r.save(update_fields=['t1','t2','actualizado'])
                    Cambio.objects.create(registro=r,autor=actor,antes=antes,despues=despues,motivo=f'Cotejo autorizado de fuente {digest[:12]} fila {f.fila}; solo notas faltantes.')
                    f.incidencias=[*f.incidencias,*[f'Cotejo posterior: {e}' for e in fila['errores']], 'Cotejo autorizado; notas oficiales existentes preservadas.']
                    f.save(update_fields=['incidencias'])
                conteos['matriculas_recuperables']+=1
        self.stdout.write(('APLICADO' if aplicar else 'VISTA PREVIA: sin cambios') + ': ' + str(dict(conteos)))
