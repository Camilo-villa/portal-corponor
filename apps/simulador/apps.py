import os
import sys
import logging
from django.apps import AppConfig

logger = logging.getLogger(__name__)

class SimuladorConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.simulador'
    verbose_name = 'Motor Autónomo de Generación Hidrometeorológica'

    def ready(self):
        # Excluir comandos administrativos de consola
        excluidos = {'migrate', 'makemigrations', 'collectstatic', 'shell', 'test', 'check', 'probar_alerta'}
        if any(cmd in sys.argv for cmd in excluidos):
            return

        # En caso de runserver, solo ejecutar en el proceso principal con reloader (o en modo --noreload)
        if 'runserver' in sys.argv:
            es_hijo_reloader = os.environ.get('RUN_MAIN') == 'true'
            es_no_reload = '--noreload' in sys.argv
            if not (es_hijo_reloader or es_no_reload):
                return

        try:
            from . import scheduler
            scheduler.iniciar()
        except Exception as e:
            logger.error(f"Error al inicializar el programador autónomo de datos: {e}", exc_info=True)
