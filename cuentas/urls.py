from django.urls import path
from . import administracion, views
from .herramientas import urlpatterns as herramientas
from .catalogos import catalogos
from .alta_admin import administrador_nuevo

app_name = 'cuentas'
urlpatterns = [
    path('panel/grupos/', administracion.grupos, name='grupos'),
    path('panel/grupos/nuevo/', administracion.grupos, {'accion':'crear'}, name='grupo_nuevo'),
    path('panel/grupos/<int:pk>/', administracion.grupos, {'accion':'editar'}, name='grupo_editar'),
    path('panel/grupos/<int:pk>/eliminar/', administracion.grupos, {'accion':'eliminar'}, name='grupo_eliminar'),
    path('panel/academico/unidad/<int:pk>/eliminar/', administracion.eliminar_unidad, name='unidad_eliminar'),
    path('acceso/', views.acceso, name='acceso'),
    path('salir/', views.salir, name='salir'),
    path('acceso/cambiar-clave/', views.cambiar_clave, name='cambiar_clave'),
    path('panel/', views.inicio, name='inicio'),
    path('panel/administracion/', views.panel_personal, {'rol': 'ADMIN'}, name='administracion'),
    path('panel/direccion/', views.panel_personal, {'rol': 'DIRECTOR'}, name='direccion'),
    path('panel/docencia/', views.panel_personal, {'rol': 'DOCENTE'}, name='docencia'),
    path('mi-seguimiento/', views.mi_seguimiento, name='mi_seguimiento'),
    path('panel/academico/', views.academico, name='academico'),
    path('panel/academico/unidad/nueva/', views.unidad_nueva, name='unidad_nueva'),
    path('panel/academico/curso/nuevo/', views.curso_nuevo, name='curso_nuevo'),
    path('panel/academico/persona/nueva/', views.persona_nueva, name='persona_nueva'),
    path('panel/academico/asignar/', views.asignar, name='asignar'),
    path('panel/academico/catalogos/', catalogos, name='catalogos'),
    path('panel/academico/cambiar-curso/', views.cambiar_curso, name='cambiar_curso'),
    path('panel/academico/curso/<int:pk>/', views.curso_editar, name='curso_editar'),
    path('panel/academico/unidad/<int:pk>/', views.unidad_editar, name='unidad_editar'),
    path('panel/academico/retirar/<str:tipo>/<int:pk>/', views.retirar, name='retirar'),
    path('panel/cuentas/', views.cuentas, name='cuentas'),
    path('panel/cuentas/administrador/nuevo/', administrador_nuevo, name='administrador_nuevo'),
    path('panel/cuentas/<int:pk>/', views.cuenta_editar, name='cuenta_editar'),
    path('panel/cuentas/<int:pk>/perfil/', views.configurar_perfil, name='configurar_perfil'),
]
urlpatterns += herramientas
