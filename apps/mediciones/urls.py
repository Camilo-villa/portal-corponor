from django.urls import path
from . import views

app_name = 'mediciones'

urlpatterns = [
    path('tiempo-real/', views.tiempo_real_view, name='tiempo_real'),
    path('historial/', views.historial_graficas_view, name='historial'),
    path('api/grafica/', views.api_datos_grafica, name='api_grafica'),
    path('api/tiempo-real/refresh/', views.api_tiempo_real_refresh, name='api_tiempo_real_refresh'),
    path('api/tablero-semanal/', views.api_tablero_semanal, name='api_tablero_semanal'),
    path('api/cron/generar-datos/', views.api_cron_generar_datos, name='api_cron_generar_datos'),
]
