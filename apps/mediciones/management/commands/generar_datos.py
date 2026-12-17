"""
Comando Django para ejecutar manualmente un ciclo de generación de datos y control de calidad.
Uso:
    python manage.py generar_datos [--anomalia] [--estacion "Los Naranjos"]
"""

from django.core.management.base import BaseCommand
from apps.simulador.services import ejecutar_ciclo

class Command(BaseCommand):
    help = "Ejecuta un ciclo inmediato de simulación y calidad para las estaciones CORPONOR"

    def add_arguments(self, parser):
        parser.add_argument(
            '--anomalia',
            action='store_true',
            help='Fuerza la inyección de un dato fuera de rango para probar alertas'
        )
        parser.add_argument(
            '--estacion',
            type=str,
            default=None,
            help='Nombre de la estación a alterar si se fuerza anomalía'
        )

    def handle(self, *args, **options):
        self.stdout.write(self.style.MIGRATE_HEADING("=== GENERACIÓN MANUAL DE DATOS CORPONOR ==="))
        forzar_anomalia = options['anomalia']
        estacion = options['estacion']

        prob = 1.0 if forzar_anomalia else 0.0
        res = ejecutar_ciclo(probabilidad_anomalia=prob, forzar_anomalia_estacion=estacion)

        self.stdout.write(self.style.SUCCESS(
            f"Ciclo finalizado:\n"
            f" - Mediciones creadas: {res.get('mediciones_creadas')}\n"
            f" - Anomalías detectadas: {res.get('anomalias_detectadas')}\n"
            f" - Alertas / Correos enviados: {res.get('alertas_enviadas')}\n"
        ))
