from django.db import models
from django.utils import timezone
from datetime import timedelta, timezone as dt_timezone

class Estacion(models.Model):
    id_estacion = models.AutoField(primary_key=True, db_column='id_estacion')
    nombre_estacion = models.CharField(max_length=100, db_column='nombre_estacion')
    tipo_estacion = models.CharField(max_length=50, null=True, blank=True, db_column='tipo_estacion')
    municipio = models.CharField(max_length=100, null=True, blank=True, db_column='municipio')
    latitud = models.FloatField(null=True, blank=True, db_column='latitud')
    longitud = models.FloatField(null=True, blank=True, db_column='longitud')
    fecha_en_linea = models.DateField(null=True, blank=True, db_column='fecha_en_linea')

    class Meta:
        db_table = 'estacion'
        verbose_name = 'Estación'
        verbose_name_plural = 'Estaciones'
        ordering = ['nombre_estacion']

    def __str__(self):
        return f"{self.nombre_estacion} ({self.municipio or 'Sin municipio'})"

    def get_ultima_medicion(self):
        """Retorna el último registro de medición recibido para esta estación."""
        return self.mediciones.order_by('-fecha_hora').first()

    def get_estado_actualizacion(self):
        """
        Calcula el estado de actualización a partir del último registro recibido.
        Frecuencia prevista: 10 minutos.
        Si han pasado más de 10 minutos (con tolerancia de 15 min), se marca como desactualizado.
        """
        ultima = self.get_ultima_medicion()
        if not ultima or not ultima.fecha_hora:
            return {
                'al_dia': False,
                'estado': 'Sin datos',
                'clase_badge': 'badge-danger',
                'color': 'danger',
                'ultimo_dato': None,
                'minutos_transcurridos': None,
                'mensaje': 'No se han recibido mediciones para esta estación.'
            }

        ahora = timezone.now()
        # Asegurar que fecha_hora sea consciente de la zona horaria en UTC
        fecha_dato = ultima.fecha_hora
        if timezone.is_naive(fecha_dato):
            fecha_dato = timezone.make_aware(fecha_dato, dt_timezone.utc)

        diferencia = ahora - fecha_dato
        minutos = int(diferencia.total_seconds() // 60)

        # Si han pasado menos o igual a 15 minutos (10 min + margen de transmisión)
        if minutos <= 15 and minutos >= 0:
            return {
                'al_dia': True,
                'estado': 'Datos disponibles',
                'clase_badge': 'badge-success',
                'color': 'success',
                'ultimo_dato': fecha_dato,
                'minutos_transcurridos': minutos,
                'mensaje': f'Al día (hace {minutos} min)'
            }
        else:
            return {
                'al_dia': False,
                'estado': 'Desactualizado',
                'clase_badge': 'badge-warning',
                'color': 'warning',
                'ultimo_dato': fecha_dato,
                'minutos_transcurridos': minutos,
                'mensaje': f'Desactualizado: último dato hace {minutos} min' if minutos > 0 else 'Dato con hora futura'
            }
