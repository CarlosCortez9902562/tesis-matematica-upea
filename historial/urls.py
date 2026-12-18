from django.urls import path
from . import aptitudes, views

app_name = 'historial'
urlpatterns = [
    path('aptitudes/', aptitudes.aptitudes, name='aptitudes'),
    path('', views.tablero, name='tablero'),
    path('cargar/', views.cargar, name='cargar'),
    path('plantilla.xlsx', views.plantilla, name='plantilla'),
    path('ficha/<int:pk>/', views.ficha, name='ficha'),
    path('documentos/<int:colegio_id>/', views.documentos, name='documentos'),
    path('documento/<int:pk>/descargar/', views.descargar_documento, name='descargar_documento'),
]
