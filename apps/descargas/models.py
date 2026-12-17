from django.db import models

class RegistroDescarga(models.Model):
    id_descarga = models.AutoField(primary_key=True, db_column='id_descarga')
    nombre_usuario = models.CharField(max_length=100, null=True, blank=True, db_column='nombre_usuario')
    correo_usuario = models.CharField(max_length=100, null=True, blank=True, db_column='correo_usuario')
    fecha_hora = models.DateTimeField(auto_now_add=True, db_column='fecha_hora')
    fecha_inicio = models.DateField(null=True, blank=True, db_column='fecha_inicio')
    fecha_fin = models.DateField(null=True, blank=True, db_column='fecha_fin')

    class Meta:
        db_table = 'registro_descarga'
        verbose_name = 'Registro de Descarga'
        verbose_name_plural = 'Registros de Descargas'
        ordering = ['-fecha_hora']

    def __str__(self):
        return f"Descarga {self.id_descarga} por {self.nombre_usuario or 'Anónimo'} ({self.fecha_hora.strftime('%Y-%m-%d %H:%M')})"
