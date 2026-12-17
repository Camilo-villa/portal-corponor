"""
Cliente MQTT Independiente para recepción de mediciones CORPONOR.
Se conecta a broker Mosquitto utilizando Paho-MQTT v2.
Valida calidad, evita duplicados y guarda en PostgreSQL.
"""

import os
import sys
import json
import time
import logging
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv

# Cargar entorno y Django para acceso al ORM
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
load_dotenv(BASE_DIR / '.env')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

import django
django.setup()

import paho.mqtt.client as mqtt
from django.db import transaction
from django.utils import timezone
from apps.estaciones.models import Estacion
from apps.mediciones.models import Medicion
from apps.calidad.services import CalidadService
from apps.alertas.services import AlertaService
from mqtt_service.message_parser import MessageParser

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s'
)
logger = logging.getLogger("CorponorMQTT")

class CorponorMQTTClient:
    def __init__(self):
        self.broker_host = os.getenv('MQTT_BROKER_HOST', 'localhost')
        self.broker_port = int(os.getenv('MQTT_BROKER_PORT', 1883))
        self.broker_user = os.getenv('MQTT_BROKER_USER', '')
        self.broker_password = os.getenv('MQTT_BROKER_PASSWORD', '')
        self.topic = os.getenv('MQTT_TOPIC_BASE', 'corponor/estaciones/+/mediciones')

        # Cache en memoria de IDs de mensajes recientes para deduplicación rápida
        self.mensajes_procesados_recientes = set()

        # Inicialización de Paho MQTT Client (v2 callback API)
        try:
            self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="corponor_portal_listener")
        except AttributeError:
            self.client = mqtt.Client(client_id="corponor_portal_listener")

        if self.broker_user and self.broker_password:
            self.client.username_pw_set(self.broker_user, self.broker_password)

        self.client.on_connect = self.on_connect
        self.client.on_disconnect = self.on_disconnect
        self.client.on_message = self.on_message

    def on_connect(self, client, userdata, flags, rc, properties=None):
        if rc == 0:
            logger.info(f"Conexión exitosa con broker MQTT en {self.broker_host}:{self.broker_port}")
            client.subscribe(self.topic, qos=1)
            logger.info(f"Suscrito exitosamente al tema: {self.topic}")
        else:
            logger.error(f"Fallo al conectar al broker MQTT. Código de retorno: {rc}")

    def on_disconnect(self, client, userdata, disconnect_flags_or_rc, reason_code=None, properties=None):
        logger.warning(f"Desconectado del broker MQTT. Intentando reconexión automática...")

    def on_message(self, client, userdata, msg):
        """Maneja cada mensaje recibido del broker."""
        try:
            logger.info(f"Mensaje recibido en tópico: {msg.topic}")
            datos_parsed, err = MessageParser.parsear_mensaje(msg.payload, msg.topic)
            if err:
                logger.error(f"Error parseando mensaje: {err}")
                return

            self.procesar_y_almacenar(datos_parsed)
        except Exception as e:
            logger.exception(f"Excepción no controlada procesando mensaje MQTT: {e}")

    def procesar_y_almacenar(self, datos):
        """Valida calidad, comprueba duplicados y guarda en PostgreSQL dentro de una transacción."""
        identificador = datos['identificador_estacion']
        fecha_hora = datos['fecha_hora']

        # Buscar la estación en PostgreSQL
        estacion = None
        if str(identificador).isdigit():
            estacion = Estacion.objects.filter(id_estacion=int(identificador)).first()
        if not estacion:
            estacion = Estacion.objects.filter(nombre_estacion__icontains=str(identificador)).first()

        if not estacion:
            logger.error(f"Estación no encontrada en base de datos para identificador: '{identificador}'")
            return

        # Control de Duplicados (Requisito 14)
        dedup_key = f"{estacion.id_estacion}_{fecha_hora.strftime('%Y%m%d%H%M%S')}"
        if dedup_key in self.mensajes_procesados_recientes:
            logger.warning(f"Mensaje duplicado descartado (en memoria): {dedup_key}")
            return

        # Consultar en base de datos si ya existe la medición exacta
        ya_existe = Medicion.objects.filter(
            id_estacion=estacion,
            fecha_hora=fecha_hora
        ).exists()
        if ya_existe:
            logger.warning(f"Mensaje duplicado descartado (ya en PostgreSQL): Estación {estacion.nombre_estacion} a las {fecha_hora}")
            self.mensajes_procesados_recientes.add(dedup_key)
            return

        # Obtener los registros previos válidos para la regla de saltos bruscos
        registros_previos = list(
            Medicion.objects.filter(
                id_estacion=estacion,
                fecha_hora__lt=fecha_hora
            ).order_by('-fecha_hora')[:10]
        )

        # Ejecutar Módulo de Validación de Calidad
        valores_dict = {
            'nivel_m': datos['nivel_m'],
            'caudal_m3s': datos['caudal_m3s'],
            'temperatura_c': datos['temperatura_c'],
            'precipitacion_mm': datos['precipitacion_mm'],
            'humedad_pct': datos['humedad_pct'],
        }
        res_calidad = CalidadService.validar_medicion(estacion, valores_dict, registros_previos)

        # Transacción segura en PostgreSQL
        with transaction.atomic():
            # Guardar medición con valores originales conservados y marcas de calidad
            medicion = Medicion.objects.create(
                id_estacion=estacion,
                fecha_hora=fecha_hora,
                nivel_m=datos['nivel_m'],
                caudal_m3s=datos['caudal_m3s'],
                temperatura_c=datos['temperatura_c'],
                precipitacion_mm=datos['precipitacion_mm'],
                humedad_pct=datos['humedad_pct'],
                estado_nivel=res_calidad['estado_nivel'],
                estado_temperatura=res_calidad['estado_temperatura'],
                estado_precipitacion=res_calidad['estado_precipitacion'],
                estado_humedad=res_calidad['estado_humedad']
            )

            # Generar alertas si existen anomalías
            for anomalia in res_calidad.get('anomalias', []):
                AlertaService.procesar_anomalia(medicion, anomalia)

        self.mensajes_procesados_recientes.add(dedup_key)
        # Mantener tamaño de caché de deduplicación acotado
        if len(self.mensajes_procesados_recientes) > 5000:
            self.mensajes_procesados_recientes.clear()

        logger.info(
            f"Medición guardada [ID {medicion.id_medicion}]: {estacion.nombre_estacion} | "
            f"Nivel: {medicion.nivel_m}m ({medicion.estado_nivel}), "
            f"Temp: {medicion.temperatura_c}°C ({medicion.estado_temperatura}), "
            f"Precip: {medicion.precipitacion_mm}mm ({medicion.estado_precipitacion})"
        )

    def iniciar(self):
        """Inicia el bucle de escucha del cliente MQTT."""
        logger.info(f"Iniciando servicio receptor MQTT CORPONOR en {self.broker_host}:{self.broker_port}...")
        try:
            self.client.connect(self.broker_host, self.broker_port, keepalive=60)
            self.client.loop_forever()
        except KeyboardInterrupt:
            logger.info("Servicio MQTT detenido por el usuario.")
            self.client.disconnect()
        except Exception as e:
            logger.error(f"Error en bucle MQTT: {e}")
            time.sleep(5)
            self.iniciar()
