from django.contrib import admin
from .models import UnidadEducativa


@admin.register(UnidadEducativa)
class UnidadAdmin(admin.ModelAdmin):
    list_display = ('codigo', 'nombre', 'es_demostracion')
    search_fields = ('codigo', 'nombre')
    filter_horizontal = ('usuarios',)

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs if request.user.is_superuser else qs.none()

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return False
    has_change_permission = has_view_permission
    has_delete_permission = has_view_permission
