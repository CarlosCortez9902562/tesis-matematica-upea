from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Usuario
from django import forms
from django.contrib.auth.forms import UserChangeForm
from .services import validar_director, validar_reactivacion


class CuentaAdminForm(UserChangeForm):
    class Meta(UserChangeForm.Meta):
        model = Usuario

    def clean(self):
        datos = super().clean()
        if self.instance.perfil in ('DIRECTOR', 'DOCENTE', 'ESTUDIANTE') and (datos.get('is_staff') or datos.get('is_superuser')):
            raise forms.ValidationError('Configura los cambios de perfil desde Cuentas del panel.')
        if self.instance.perfil == 'ADMIN' and not (datos.get('is_staff') and datos.get('is_superuser')):
            raise forms.ValidationError('Configura los cambios de perfil desde Cuentas del panel.')
        if self.instance.pk and not datos.get('is_active', False):
            anterior = Usuario.objects.get(pk=self.instance.pk)
            validar_director(anterior)
        if self.instance.pk and datos.get('is_active') and not Usuario.objects.get(pk=self.instance.pk).is_active:
            validar_reactivacion(self.instance)
        return datos


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    form = CuentaAdminForm
    list_display = ('username', 'codigo', 'perfil', 'unidad', 'is_active')
    readonly_fields = ('codigo', 'perfil', 'unidad', 'alumno', 'cambiar_clave')
    fieldsets = UserAdmin.fieldsets + (('Perfil académico', {'fields': ('codigo', 'perfil', 'unidad', 'alumno', 'cambiar_clave')}),)

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        if change:
            from historial.models import UnidadEducativa
            if obj.unidad_id:
                UnidadEducativa.objects.select_for_update().get(pk=obj.unidad_id)
            anterior = Usuario.objects.select_for_update().get(pk=obj.pk)
            if not obj.is_active:
                validar_director(anterior)
            elif not anterior.is_active:
                validar_reactivacion(obj)
        super().save_model(request, obj, form, change)
