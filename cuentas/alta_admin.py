from django import forms
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_http_methods
import secrets

from .acceso import exigir, personal_requerido
from .services import clave_temporal
from .views import entregar


class AdminForm(forms.Form):
    nombres = forms.CharField(label='Nombres y apellidos', max_length=150)


@personal_requerido
@never_cache
@sensitive_variables()
@require_http_methods(['GET', 'POST'])
def administrador_nuevo(request):
    exigir(request, ('ADMIN',))
    form = AdminForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        while True:
            identificador = secrets.token_hex(5)
            clave = clave_temporal()
            try:
                with transaction.atomic():
                    cuenta = get_user_model().objects.create_superuser(
                        username=f'admin{identificador}', password=clave, codigo=f'ADM-{identificador.upper()}',
                        perfil='ADMIN', first_name=form.cleaned_data['nombres'], cambiar_clave=True,
                    )
            except IntegrityError:
                continue
            break
        return entregar(request, [{'codigo': cuenta.codigo, 'usuario': cuenta.username, 'clave': clave, 'perfil': 'Administrador general'}])
    return render(request, 'cuentas/formulario.html', {'form': form, 'titulo': 'Crear cuenta de administrador general', 'boton': 'Crear cuenta'})
