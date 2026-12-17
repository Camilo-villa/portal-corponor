from datetime import timezone as dt_timezone
from django.db import models
from django.utils import timezone
from apps.mediciones.models import Medicion

class Alerta(models.Model):
    id_alerta = models.AutoField(primary_key=True, db_column='id_alerta')
    id_medicion = models.ForeignKey(
        Medicion,
        on_delete=models.CASCADE,
        db_column='id_medicion',
        related_name='alertas'
    )
    variable = models.CharField(max_length=50, db_column='variable')
    motivo = models.CharField(max_length=200, db_column='motivo')
    fecha_hora = models.DateTimeField(auto_now_add=True, db_column='fecha_hora')

    class Meta:
        db_table = 'alerta'
        verbose_name = 'Alerta'
        verbose_name_plural = 'Alertas'
        ordering = ['-fecha_hora']

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        if instance.fecha_hora and timezone.is_naive(instance.fecha_hora):
            instance.fecha_hora = timezone.localtime(timezone.make_aware(instance.fecha_hora, dt_timezone.utc))
        return instance

    def __str__(self):
        return f"Alerta {self.id_alerta}: {self.variable} - {self.motivo} ({self.fecha_hora.strftime('%Y-%m-%d %H:%M')})"


class Destinatario(models.Model):
    id_destinatario = models.AutoField(primary_key=True, db_column='id_destinatario')
    nombre_destinatario = models.CharField(max_length=100, db_column='nombre_destinatario')
    correo_destinatario = models.CharField(max_length=100, db_column='correo_destinatario')
    rol = models.CharField(max_length=50, null=True, blank=True, db_column='rol')
    activo = models.BooleanField(default=True, db_column='activo')

    class Meta:
        db_table = 'destinatario'
        verbose_name = 'Destinatario de Alertas'
        verbose_name_plural = 'Destinatarios de Alertas'
        ordering = ['nombre_destinatario']

    def __str__(self):
        estado = "Activo" if self.activo else "Inactivo"
        return f"{self.nombre_destinatario} <{self.correo_destinatario}> ({self.rol or 'Sin rol'}) - {estado}"


class AlertaDestinatario(models.Model):
    # Clave foránea a Alerta
    id_alerta = models.ForeignKey(
        Alerta,
        on_delete=models.CASCADE,
        db_column='id_alerta',
        related_name='destinatarios_envio',
        primary_key=True # Marca la primera columna de la clave compuesta
    )
    # Clave foránea a Destinatario
    id_destinatario = models.ForeignKey(
        Destinatario,
        on_delete=models.CASCADE,
        db_column='id_destinatario',
        related_name='alertas_recibidas'
    )
    estado_envio = models.CharField(max_length=30, default='PENDIENTE', db_column='estado_envio') # 'ENVIADO', 'FALLIDO', 'PENDIENTE'
    fecha_envio = models.DateTimeField(null=True, blank=True, db_column='fecha_envio')
    intentos = models.IntegerField(default=1, db_column='intentos')
    error_detalle = models.TextField(null=True, blank=True, db_column='error_detalle')

    class Meta:
        db_table = 'alerta_destinatario'
        verbose_name = 'Envío de Alerta a Destinatario'
        verbose_name_plural = 'Envíos de Alertas a Destinatarios'
        unique_together = (('id_alerta', 'id_destinatario'),)

    def __str__(self):
        return f"Alerta {self.id_alerta_id} -> {self.id_destinatario.nombre_destinatario}: {self.estado_envio}"
