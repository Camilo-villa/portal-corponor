from django.contrib import admin
from .models import Medicion

@admin.register(Medicion)
class MedicionAdmin(admin.ModelAdmin):
    list_display = (
        'id_medicion', 'id_estacion', 'fecha_hora',
        'nivel_m', 'caudal_m3s', 'temperatura_c', 'precipitacion_mm', 'humedad_pct',
        'estado_nivel', 'estado_temperatura', 'estado_precipitacion', 'estado_humedad'
    )
    list_filter = ('id_estacion', 'estado_nivel', 'estado_temperatura', 'estado_precipitacion', 'estado_humedad')
    date_hierarchy = 'fecha_hora'
    search_fields = ('id_estacion__nombre_estacion',)
