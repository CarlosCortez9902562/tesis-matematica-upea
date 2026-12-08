from django.contrib.admin import AdminSite
from django.contrib.admin.apps import AdminConfig


class SitioAdministracion(AdminSite):
    site_header = 'Matemática · Administración'
    site_title = 'Matemática'

    def has_permission(self, request):
        return super().has_permission(request) and (request.user.is_superuser or not request.user.perfil)


class AdministracionConfig(AdminConfig):
    default_site = 'cuentas.admin_site.SitioAdministracion'
