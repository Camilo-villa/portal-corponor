from datetime import timezone as dt_timezone
from django.db import models
from django.utils import timezone
from apps.estaciones.models import Estacion

class Medicion(models.Model):
    id_medicion = models.AutoField(primary_key=True, db_column='id_medicion')
    id_estacion = models.ForeignKey(
        Estacion,
        on_delete=models.CASCADE,
        db_column='id_estacion',
        related_name='mediciones'
    )
    fecha_hora = models.DateTimeField(db_column='fecha_hora')
    nivel_m = models.FloatField(null=True, blank=True, db_column='nivel_m')
    caudal_m3s = models.FloatField(null=True, blank=True, db_column='caudal_m3s')
    temperatura_c = models.FloatField(null=True, blank=True, db_column='temperatura_c')
    precipitacion_mm = models.FloatField(null=True, blank=True, db_column='precipitacion_mm')
    humedad_pct = models.FloatField(null=True, blank=True, db_column='humedad_pct')
    
    # Estados de calidad: 'Válido', 'Sospechoso', 'Inválido', 'Faltante'
    estado_nivel = models.CharField(max_length=30, default='Válido', db_column='estado_nivel')
    estado_temperatura = models.CharField(max_length=30, default='Válido', db_column='estado_temperatura')
    estado_precipitacion = models.CharField(max_length=30, default='Válido', db_column='estado_precipitacion')
    estado_humedad = models.CharField(max_length=30, default='Válido', db_column='estado_humedad')

    # Trazabilidad de origen de la medición: REAL o SIMULACION
    ORIGEN_CHOICES = [
        ('REAL', 'Dato Real'),
        ('SIMULACION', 'Simulación de Datos'),
    ]
    origen = models.CharField(
        max_length=20,
        default='REAL',
        choices=ORIGEN_CHOICES,
        db_column='origen'
    )

    class Meta:
        db_table = 'medicion'
        verbose_name = 'Medición Hidrometeorológica'
        verbose_name_plural = 'Mediciones Hidrometeorológicas'
        ordering = ['-fecha_hora']
        indexes = [
            models.Index(fields=['id_estacion', '-fecha_hora']),
        ]

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        if instance.fecha_hora and timezone.is_naive(instance.fecha_hora):
            instance.fecha_hora = timezone.localtime(timezone.make_aware(instance.fecha_hora, dt_timezone.utc))
        return instance

    def __str__(self):
        return f"{self.id_estacion.nombre_estacion} - {self.fecha_hora.strftime('%Y-%m-%d %H:%M')}"

    @property
    def caudal_ls(self):
        """Retorna el caudal en litros por segundo (l/s). 1 m³/s = 1000 l/s."""
        if self.caudal_m3s is not None:
            return round(self.caudal_m3s * 1000.0, 2)
        # Si no hay caudal pero hay nivel, se puede estimar con curva de calibración preliminar Q = a * h^b
        if self.nivel_m is not None and self.nivel_m > 0:
            # Relación preliminar típica para río Pamplonita: Q(l/s) ~ 1500 * (nivel)^1.6
            return round(1500.0 * (self.nivel_m ** 1.6), 2)
        return None

    @property
    def estado_general(self):
        """
        Retorna 'Inválido' si alguna variable viola límites físicos gruesos.
        Retorna 'Sospechoso' si alguna variable es sospechosa.
        Retorna 'Válido' si todas son válidas.
        """
        estados = [self.estado_nivel, self.estado_temperatura, self.estado_precipitacion, self.estado_humedad]
        if any(e == 'Inválido' for e in estados):
            return 'Inválido'
        if any(e == 'Sospechoso' for e in estados):
            return 'Sospechoso'
        if any(e == 'Faltante' for e in estados):
            return 'Parcial'
        return 'Válido'

    @property
    def es_simulado(self):
        """Retorna True si la medición proviene del simulador de datos."""
        return self.origen == 'SIMULACION'
