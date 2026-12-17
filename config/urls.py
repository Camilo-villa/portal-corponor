"""
Configuración de URLs para el Portal CORPONOR.
Plataforma 100% de consulta y visualización pública (sin administración web ni login).
"""

from django.urls import path, include
from apps.estaciones import views as estaciones_views

urlpatterns = [
    # Vista principal (Inicio y Mapa)
    path('', estaciones_views.dashboard_view, name='dashboard'),
    
    # Módulos públicos
    path('estaciones/', include('apps.estaciones.urls', namespace='estaciones')),
    path('mediciones/', include('apps.mediciones.urls', namespace='mediciones')),
    path('alertas/', include('apps.alertas.urls', namespace='alertas')),
    path('descargas/', include('apps.descargas.urls', namespace='descargas')),
    
]
