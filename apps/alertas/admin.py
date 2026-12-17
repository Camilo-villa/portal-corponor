from django.contrib import admin
from .models import Alerta, Destinatario, AlertaDestinatario

@admin.register(Alerta)
class AlertaAdmin(admin.ModelAdmin):
    list_display = ('id_alerta', 'id_medicion', 'variable', 'motivo', 'fecha_hora')
    list_filter = ('variable', 'fecha_hora')
    search_fields = ('variable', 'motivo', 'id_medicion__id_estacion__nombre_estacion')
    date_hierarchy = 'fecha_hora'

@admin.register(Destinatario)
class DestinatarioAdmin(admin.ModelAdmin):
    list_display = ('id_destinatario', 'nombre_destinatario', 'correo_destinatario', 'rol', 'activo')
    list_filter = ('activo', 'rol')
    search_fields = ('nombre_destinatario', 'correo_destinatario')

@admin.register(AlertaDestinatario)
class AlertaDestinatarioAdmin(admin.ModelAdmin):
    list_display = ('id_alerta', 'id_destinatario', 'estado_envio', 'fecha_envio')
    list_filter = ('estado_envio', 'fecha_envio')
