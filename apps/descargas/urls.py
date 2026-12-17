from django.urls import path
from . import views

app_name = 'descargas'

urlpatterns = [
    path('', views.centro_descargas_view, name='index'),
    path('csv/', views.exportar_csv_view, name='exportar_csv'),
]
