from django import forms
from django.conf import settings
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.urls import path, reverse

from .models import Curso, Estudiante, GestionAcademica, Inscripcion
from .services import cerrar_gestion, inscribir_estudiante, reabrir_gestion
from .views import prediccion_anual_demo, previsualizar_matematica


@admin.register(GestionAcademica)
class GestionAcademicaAdmin(admin.ModelAdmin):
    list_display = ("anio", "estado")
    list_filter = ("estado",)
    search_fields = ("=anio",)
    ordering = ("-anio",)
    readonly_fields = ("estado",)
    fields = ("anio", "estado")
    actions = ("cerrar_seleccionadas", "reabrir_seleccionadas")

    def has_delete_permission(self, request, obj=None):
        return False

    def has_cerrar_permission(self, request):
        return request.user.has_perms(
            (
                "academico.change_gestionacademica",
                "academico.cerrar_gestionacademica",
            )
        )

    def has_reabrir_permission(self, request):
        return request.user.has_perms(
            (
                "academico.change_gestionacademica",
                "academico.reabrir_gestionacademica",
            )
        )

    def _ejecutar_accion(self, request, queryset, servicio, descripcion):
        modificadas = 0
        sin_cambios = 0

        with transaction.atomic():
            for gestion_id in queryset.order_by("pk").values_list(
                "pk", flat=True
            ):
                gestion, cambio = servicio(
                    usuario=request.user,
                    gestion_id=gestion_id,
                )

                if cambio:
                    self.log_change(request, gestion, descripcion)
                    modificadas += 1
                else:
                    sin_cambios += 1

        self.message_user(
            request,
            (
                f"Gestiones modificadas: {modificadas}. "
                f"Sin cambios: {sin_cambios}."
            ),
            level=messages.SUCCESS if modificadas else messages.INFO,
        )

    @admin.action(
        description="Cerrar gestiones seleccionadas",
        permissions=["cerrar"],
    )
    def cerrar_seleccionadas(self, request, queryset):
        self._ejecutar_accion(
            request,
            queryset,
            cerrar_gestion,
            "Estado cambiado de Abierta a Cerrada.",
        )

    @admin.action(
        description="Reabrir gestiones seleccionadas",
        permissions=["reabrir"],
    )
    def reabrir_seleccionadas(self, request, queryset):
        self._ejecutar_accion(
            request,
            queryset,
            reabrir_gestion,
            "Estado cambiado de Cerrada a Abierta.",
        )

@admin.register(Curso)
class CursoAdmin(admin.ModelAdmin):
    list_display = ("grado", "paralelo")
    list_filter = ("grado",)
    search_fields = ("paralelo",)
    ordering = ("grado", "paralelo")
    fields = ("grado", "paralelo")

    def has_delete_permission(self, request, obj=None):
        return False

@admin.register(Estudiante)
class EstudianteAdmin(admin.ModelAdmin):
    list_display = ("codigo", "activo")
    list_filter = ("activo",)
    search_fields = ("codigo",)
    ordering = ("codigo",)
    fields = ("codigo", "activo")

    def get_readonly_fields(self, request, obj=None):
        if obj is not None:
            return ("codigo",)
        return ()

    def has_delete_permission(self, request, obj=None):
        return False

class InscripcionAdminForm(forms.ModelForm):
    class Meta:
        model = Inscripcion
        fields = ("estudiante", "gestion", "curso")

    def clean(self):
        datos = super().clean()

        if self.instance.pk:
            return datos

        gestion = datos.get("gestion")
        estudiante = datos.get("estudiante")

        # Este formulario se utiliza dentro de la transacción del admin.
        # El orden de bloqueo coincide con el servicio de inscripción.
        if gestion is not None:
            gestion = (
                GestionAcademica.objects
                .select_for_update()
                .filter(pk=gestion.pk)
                .first()
            )

            if gestion is None:
                self.add_error(
                    "gestion",
                    "La gestión seleccionada ya no existe.",
                )
            elif gestion.estado != GestionAcademica.Estado.ABIERTA:
                self.add_error(
                    "gestion",
                    "No se pueden registrar inscripciones "
                    "en una gestión cerrada.",
                )
            else:
                datos["gestion"] = gestion

        if estudiante is not None:
            estudiante = (
                Estudiante.objects
                .select_for_update()
                .filter(pk=estudiante.pk)
                .first()
            )

            if estudiante is None:
                self.add_error(
                    "estudiante",
                    "El estudiante seleccionado ya no existe.",
                )
            elif not estudiante.activo:
                self.add_error(
                    "estudiante",
                    "No se puede inscribir a un estudiante inactivo.",
                )
            else:
                datos["estudiante"] = estudiante

        # El ModelForm comprobará también la restricción de duplicados.
        return datos


@admin.register(Inscripcion)
class InscripcionAdmin(admin.ModelAdmin):
    form = InscripcionAdminForm
    change_list_template = "admin/academico/inscripcion/change_list.html"
    list_display = ("estudiante", "gestion", "curso")
    list_filter = ("gestion", "curso")
    search_fields = ("estudiante__codigo",)
    list_select_related = ("estudiante", "gestion", "curso")
    fields = ("estudiante", "gestion", "curso")
    ordering = (
        "-gestion__anio",
        "curso__grado",
        "curso__paralelo",
        "estudiante__codigo",
    )
    actions = None

    def get_urls(self):
        return [
            path(
                "prediccion-anual-demo/",
                self.admin_site.admin_view(self.prediccion_anual_demo),
                name="academico_inscripcion_prediccion_anual_demo",
            ),
            path(
                "vista-previa-matematica/",
                self.admin_site.admin_view(self.vista_previa_matematica),
                name="academico_inscripcion_vista_previa_matematica",
            ),
        ] + super().get_urls()

    def changelist_view(self, request, extra_context=None):
        context = {**(extra_context or {})}
        if getattr(settings, "MODO_DEMOSTRACION", False):
            context["seguimiento_url"] = reverse("seguimiento:tablero")
        if self.admin_site.has_permission(request) and self.has_view_permission(request):
            context["vista_previa_matematica_url"] = reverse(
                "admin:academico_inscripcion_vista_previa_matematica",
                current_app=self.admin_site.name,
            )
            context["prediccion_anual_demo_url"] = reverse(
                "admin:academico_inscripcion_prediccion_anual_demo",
                current_app=self.admin_site.name,
            )
        return super().changelist_view(request, extra_context=context)

    def vista_previa_matematica(self, request):
        if not self.has_view_permission(request):
            raise PermissionDenied
        return previsualizar_matematica(request, self)

    def prediccion_anual_demo(self, request):
        if not self.has_view_permission(request):
            raise PermissionDenied
        return prediccion_anual_demo(request, self)

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        if change:
            raise PermissionDenied(
                "No se permite modificar inscripciones existentes."
            )

        inscripcion = inscribir_estudiante(
            usuario=request.user,
            estudiante_id=obj.estudiante_id,
            gestion_id=obj.gestion_id,
            curso_id=obj.curso_id,
        )

        # El servicio ya guardó el registro.
        # Actualizamos el objeto que usará el admin para su historial.
        obj.pk = inscripcion.pk
        obj._state.adding = False
        obj._state.db = inscripcion._state.db
