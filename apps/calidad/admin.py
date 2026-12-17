from django.contrib import admin
from .models import Umbral

@admin.register(Umbral)
class UmbralAdmin(admin.ModelAdmin):
    list_display = ('id_umbral', 'id_estacion', 'variable', 'tipo_filtro', 'valor_minimo', 'valor_maximo', 'aplica_salto_brusco')
    list_filter = ('id_estacion', 'variable', 'tipo_filtro', 'aplica_salto_brusco')
    search_fields = ('variable', 'tipo_filtro', 'id_estacion__nombre_estacion')
