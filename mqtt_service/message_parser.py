"""
Módulo de parseo y validación de mensajes MQTT para CORPONOR.
"""

import json
import logging
from datetime import datetime
from django.utils import timezone

logger = logging.getLogger(__name__)

class MessageParser:
    @staticmethod
    def parsear_mensaje(payload_bytes, topic=""):
        """
        Parsea e interpreta el mensaje JSON recibido por MQTT.
        
        Soporta los formatos comunes de estaciones LoRa / IoT:
        {
            "estacion": "Los Naranjos",  # o "id_estacion": 1
            "timestamp": "2026-11-05T10:40:00-05:00",
            "nivel_m": 1.42,
            "caudal_ls": 2100.0,
            "caudal_m3s": 2.1,
            "temperatura_c": 19.6,
            "precipitacion_mm": 2.4,
            "humedad_pct": 78.0
        }
        """
        try:
            texto = payload_bytes.decode('utf-8')
            data = json.loads(texto)
        except Exception as e:
            logger.error(f"Error decodificando payload JSON: {e}")
            return None, "JSON inválido o malformado"

        if not isinstance(data, dict):
            return None, "El payload no es un objeto JSON"

        # 1. Identificar la estación
        identificador_estacion = data.get('id_estacion') or data.get('estacion')
        if not identificador_estacion and topic:
            # Extraer del tópico si tiene estructura corponor/estaciones/<id>/mediciones
            partes = topic.strip('/').split('/')
            if len(partes) >= 3 and partes[1] == 'estaciones':
                identificador_estacion = partes[2]

        if not identificador_estacion:
            return None, "No se encontró identificador de estación en mensaje o tópico"

        # 2. Identificar y convertir marca de tiempo
        ts_str = data.get('timestamp') or data.get('fecha_hora')
        fecha_hora = None
        if ts_str:
            formatos = [
                "%Y-%m-%dT%H:%M:%S%z",
                "%Y-%m-%dT%H:%M:%S",
                "%Y-%m-%d %H:%M:%S",
                "%Y-%m-%d %H:%M",
            ]
            for fmt in formatos:
                try:
                    fecha_hora = datetime.strptime(ts_str, fmt)
                    break
                except ValueError:
                    pass

        if not fecha_hora:
            fecha_hora = timezone.now()
        elif timezone.is_naive(fecha_hora):
            fecha_hora = timezone.make_aware(fecha_hora, timezone.get_current_timezone())

        # 3. Extraer valores numéricos
        def to_float(val):
            if val is None or val == "":
                return None
            try:
                return float(val)
            except (ValueError, TypeError):
                return None

        nivel_m = to_float(data.get('nivel_m', data.get('nivel')))
        
        caudal_m3s = to_float(data.get('caudal_m3s'))
        if caudal_m3s is None and data.get('caudal_ls') is not None:
            c_ls = to_float(data.get('caudal_ls'))
            if c_ls is not None:
                caudal_m3s = c_ls / 1000.0

        temperatura_c = to_float(data.get('temperatura_c', data.get('temperatura')))
        precipitacion_mm = to_float(data.get('precipitacion_mm', data.get('precipitacion')))
        humedad_pct = to_float(data.get('humedad_pct', data.get('humedad')))

        mensaje_procesado = {
            'identificador_estacion': identificador_estacion,
            'fecha_hora': fecha_hora,
            'nivel_m': nivel_m,
            'caudal_m3s': caudal_m3s,
            'temperatura_c': temperatura_c,
            'precipitacion_mm': precipitacion_mm,
            'humedad_pct': humedad_pct,
            'raw_payload': data
        }

        return mensaje_procesado, None
