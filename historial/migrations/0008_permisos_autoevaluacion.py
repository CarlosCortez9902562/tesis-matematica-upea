from django.db import migrations


def ampliar_grupos(apps, schema_editor):
    Grupo = apps.get_model('auth', 'Group')
    Permiso = apps.get_model('auth', 'Permission')
    Tipo = apps.get_model('contenttypes', 'ContentType')
    tipo, _ = Tipo.objects.get_or_create(app_label='historial', model='autoevaluacion')
    for accion in ('add', 'change'):
        permiso, _ = Permiso.objects.get_or_create(content_type=tipo, codename=f'{accion}_autoevaluacion',
                                                   defaults={'name': f'Can {accion} autoevaluacion'})
        for grupo in Grupo.objects.filter(name__in=('Perfil Director', 'Perfil Docente')):
            grupo.permissions.add(permiso)


class Migration(migrations.Migration):
    dependencies = [('historial', '0007_bajaunidad_autoevaluacion')]
    operations = [migrations.RunPython(ampliar_grupos, migrations.RunPython.noop)]
