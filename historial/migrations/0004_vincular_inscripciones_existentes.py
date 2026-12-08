from django.db import migrations


def vincular(apps, schema_editor):
    Registro = apps.get_model('historial', 'RegistroAnual')
    Oferta = apps.get_model('historial', 'CursoUnidad')
    Curso = apps.get_model('academico', 'Curso')
    Gestion = apps.get_model('academico', 'GestionAcademica')
    Unidad = apps.get_model('historial', 'UnidadEducativa')
    for unidad in Unidad.objects.all():
        unidad.nombre = unidad.nombre.strip().upper()
        unidad.save(update_fields=['nombre'])
    for registro in Registro.objects.select_related('alumno__colegio').iterator():
        gestion, _ = Gestion.objects.get_or_create(anio=registro.gestion)
        curso, _ = Curso.objects.get_or_create(grado=registro.grado, paralelo=registro.paralelo)
        identificador = ''.join(c for c in registro.alumno.colegio.codigo.upper() if c.isalnum())[:12]
        oferta, _ = Oferta.objects.get_or_create(
            unidad_id=registro.alumno.colegio_id, gestion=gestion, curso=curso,
            defaults={'codigo': f'{identificador}{registro.grado}{registro.paralelo}'},
        )
        registro.curso_unidad = oferta
        registro.save(update_fields=['curso_unidad'])


class Migration(migrations.Migration):
    dependencies = [
        ('historial', '0003_unidadeducativa_anio_creacion_and_more'),
        ('cuentas', '0002_correlativocuenta_usuario_alumno_and_more'),
    ]
    operations = [migrations.RunPython(vincular, migrations.RunPython.noop)]
