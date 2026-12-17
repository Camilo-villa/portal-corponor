from django.contrib import admin
from .models import RegistroDescarga

@admin.register(RegistroDescarga)
class RegistroDescargaAdmin(admin.ModelAdmin):
    list_display = ('id_descarga', 'nombre_usuario', 'correo_usuario', 'fecha_hora', 'fecha_inicio', 'fecha_fin')
    search_fields = ('nombre_usuario', 'correo_usuario')
    date_hierarchy = 'fecha_hora'
