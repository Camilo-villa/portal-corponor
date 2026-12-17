from django.contrib import admin
from .models import Estacion

@admin.register(Estacion)
class EstacionAdmin(admin.ModelAdmin):
    list_display = ('id_estacion', 'nombre_estacion', 'tipo_estacion', 'municipio', 'latitud', 'longitud', 'fecha_en_linea')
    search_fields = ('nombre_estacion', 'municipio', 'tipo_estacion')
    list_filter = ('tipo_estacion', 'municipio')
