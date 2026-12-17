from django.urls import path
from . import views

app_name = 'alertas'

urlpatterns = [
    path('api/lista/', views.lista_alertas_api, name='api_lista'),
]
