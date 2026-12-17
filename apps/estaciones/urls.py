from django.urls import path
from . import views

app_name = 'estaciones'

urlpatterns = [
    path('<int:estacion_id>/', views.detalle_estacion_view, name='detalle'),
    path('api/geojson/', views.api_estaciones_geojson, name='api_geojson'),
    path('api/capas/<str:capa_nombre>/', views.api_capa_geojson, name='api_capa'),
]
