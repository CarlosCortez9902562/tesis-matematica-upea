"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.conf import settings
from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    path('', include('cuentas.urls', namespace='cuentas')),
    path('admin/auth/group/', RedirectView.as_view(pattern_name='cuentas:grupos', query_string=True)),
    path('admin/auth/group/add/', RedirectView.as_view(pattern_name='cuentas:grupo_nuevo')),
    path('admin/auth/group/<int:pk>/change/', RedirectView.as_view(pattern_name='cuentas:grupo_editar')),
    path('admin/auth/group/<int:pk>/delete/', RedirectView.as_view(pattern_name='cuentas:grupo_eliminar')),
    path('admin/', admin.site.urls),
    path('seguimiento/', include('historial.urls', namespace='historial')),
    path('', RedirectView.as_view(pattern_name='cuentas:inicio')),
]

if getattr(settings, "MODO_DEMOSTRACION", False):
    urlpatterns += [
        path("demostracion/", include("academico.seguimiento", namespace="seguimiento")),
    ]
