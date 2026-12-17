"""
Programador de tareas en segundo plano (Scheduler) para el Portal CORPONOR.
Ejecuta la generación hidrometeorológica cada 10 minutos de forma autónoma en el backend.
"""

import logging
import threading
import time
from datetime import timedelta
from django.utils import timezone
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

logger = logging.getLogger(__name__)

_scheduler = None
_iniciado = False
_lock = threading.Lock()


def _ejecucion_inicial_si_es_necesario():
    """
    Verifica al arrancar el servidor si los datos de las estaciones están desactualizados
    (más de 10 minutos sin registros) y, en tal caso, genera un ciclo de inmediato para
    que el portal esté al día en color verde desde el primer segundo.
    """
    time.sleep(2)  # Breve pausa para asegurar que Django y la base de datos estén completamente listos
    try:
        from apps.estaciones.models import Estacion
        from .services import ejecutar_ciclo, rellenar_historial_reciente

        estaciones = Estacion.objects.all()
        requiere_actualizacion = False

        ahora = timezone.now()
        for est in estaciones:
            ultima = est.get_ultima_medicion()
            if not ultima or (ahora - ultima.fecha_hora) > timedelta(minutes=10):
                requiere_actualizacion = True
                break

        if requiere_actualizacion:
            logger.info("Detectadas estaciones con datos desactualizados. Rellenando historial reciente...")
            rellenar_historial_reciente(horas=24)
            ejecutar_ciclo()
        else:
            logger.info("Estaciones al día. Próximo ciclo programado según intervalo.")
    except Exception as e:
        logger.error(f"Error en verificación inicial de datos: {e}", exc_info=True)


def iniciar():
    """
    Inicia el BackgroundScheduler con ejecución alineada al reloj (:00, :10, :20, ...).
    Garantiza una única instancia activa mediante bloqueo seguro.
    """
    global _scheduler, _iniciado
    with _lock:
        if _iniciado or (_scheduler and _scheduler.running):
            return

        from .services import ejecutar_ciclo

        _scheduler = BackgroundScheduler(timezone="America/Bogota")

        # Programar tarea recurrente cada 10 minutos, alineada al reloj
        _scheduler.add_job(
            ejecutar_ciclo,
            trigger=CronTrigger(minute="*/10", timezone="America/Bogota"),
            id="ciclo_hidrometeorologico_corponor",
            name="Generador Autónomo Hidrometeorológico CORPONOR (Cada 10 min)",
            max_instances=1,
            coalesce=True,
            misfire_grace_time=120,
            replace_existing=True
        )

        _scheduler.start()
        _iniciado = True
        logger.info(">>> [CORPONOR] Programador autónomo iniciado: Generación cada 10 minutos activa.")

        # Hilo en segundo plano para verificar si se requiere ciclo inicial de puesta al día
        hilo_arranque = threading.Thread(target=_ejecucion_inicial_si_es_necesario, daemon=True)
        hilo_arranque.start()


def detener():
    """Detiene el scheduler de forma limpia si el servidor se apaga."""
    global _scheduler, _iniciado
    with _lock:
        if _scheduler and _scheduler.running:
            _scheduler.shutdown(wait=False)
            _iniciado = False
            logger.info(">>> [CORPONOR] Programador autónomo detenido.")