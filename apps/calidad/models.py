from django.db import models
from apps.estaciones.models import Estacion

class Umbral(models.Model):
    id_umbral = models.AutoField(primary_key=True, db_column='id_umbral')
    id_estacion = models.ForeignKey(
        Estacion,
        on_delete=models.CASCADE,
        db_column='id_estacion',
        related_name='umbrales'
    )
    variable = models.CharField(max_length=50, db_column='variable')
    tipo_filtro = models.CharField(max_length=50, null=True, blank=True, db_column='tipo_filtro') # 'grueso', 'fino'
    valor_minimo = models.FloatField(null=True, blank=True, db_column='valor_minimo')
    valor_maximo = models.FloatField(null=True, blank=True, db_column='valor_maximo')
    aplica_salto_brusco = models.BooleanField(default=False, db_column='aplica_salto_brusco')

    class Meta:
        db_table = 'umbral'
        verbose_name = 'Umbral de Calidad'
        verbose_name_plural = 'Umbrales de Calidad'
        ordering = ['id_estacion', 'variable', 'tipo_filtro']

    def __str__(self):
        return f"{self.id_estacion.nombre_estacion} - {self.variable} ({self.tipo_filtro}): [{self.valor_minimo} a {self.valor_maximo}]"
