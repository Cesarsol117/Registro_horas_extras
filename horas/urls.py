from django.urls import path
from . import views

app_name = 'horas'

urlpatterns = [
    path('', views.registro, name='registro'),
    path('nuevo/', views.registro_crear, name='registro_crear'),
    path('editar/<int:pk>/', views.registro_editar, name='registro_editar'),
    path('borrar/<int:pk>/', views.registro_borrar, name='registro_borrar'),

    path('resumen/', views.resumen, name='resumen'),
    path('resumen/exportar/', views.exportar_excel, name='exportar_excel'),

    path('precios/', views.precios, name='precios'),
    path('precios/salario/', views.guardar_salario, name='guardar_salario'),
    path('precios/manual/', views.guardar_precios_manuales, name='guardar_precios'),
    path('precios/recargo/', views.guardar_recargo, name='guardar_recargo'),
]
