"""
Simulador MQTT de Pruebas para Estaciones CORPONOR (Los Naranjos y Bochalema).
Herramienta de pruebas para verificar la recepción, control de calidad y alertas.
"""

import os
import sys
import json
import time
import random
import argparse
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / '.env')

import paho.mqtt.client as mqtt

BROKER_HOST = os.getenv('MQTT_BROKER_HOST', 'localhost')
BROKER_PORT = int(os.getenv('MQTT_BROKER_PORT', 1883))
BROKER_USER = os.getenv('MQTT_BROKER_USER', '')
BROKER_PASSWORD = os.getenv('MQTT_BROKER_PASSWORD', '')

ESTACIONES_SIMULADAS = [
    {
        'id_estacion': 1,
        'nombre': 'Los Naranjos',
        'topic': 'corponor/estaciones/1/mediciones',
        'nivel_base': 1.35,
        'temp_base': 19.5,
        'humedad_base': 80.0
    },
    {
        'id_estacion': 2,
        'nombre': 'Bochalema',
        'topic': 'corponor/estaciones/2/mediciones',
        'nivel_base': 1.60,
        'temp_base': 23.0,
        'humedad_base': 74.0
    }
]

def generar_medicion(estacion_cfg, escenario='normal', paso=0):
    """Genera un paquete de medición con escenario normal o anómalo."""
    timestamp = datetime.now().strftime("%Y-%m-%dT%H:%M:%S-05:00")
    
    # Valores normales con pequeñas fluctuaciones realistas
    nivel = round(estacion_cfg['nivel_base'] + random.uniform(-0.08, 0.08), 2)
    temperatura = round(estacion_cfg['temp_base'] + random.uniform(-0.5, 0.5), 1)
    precipitacion = round(random.choice([0.0, 0.0, 0.0, 0.2, 0.4, 0.8]), 1)
    humedad = round(min(100.0, max(20.0, estacion_cfg['humedad_base'] + random.uniform(-3.0, 3.0))), 1)
    
    # Caudal derivado de nivel: Q (m³/s) ~ 1.5 * nivel^1.6
    caudal_m3s = round(1.5 * (nivel ** 1.6), 3)
    caudal_ls = round(caudal_m3s * 1000.0, 1)

    # Inyección de escenarios de prueba
    if escenario == 'lluvia_fuerte':
        precipitacion = round(random.uniform(15.0, 35.0), 1)
        nivel = round(estacion_cfg['nivel_base'] + random.uniform(0.6, 1.2), 2)
        caudal_m3s = round(1.5 * (nivel ** 1.6), 3)
        caudal_ls = round(caudal_m3s * 1000.0, 1)
        humedad = round(random.uniform(92.0, 98.0), 1)
        temperatura = round(estacion_cfg['temp_base'] - random.uniform(2.0, 3.5), 1)

    elif escenario == 'anomalia_gruesa':
        # Valor que rompe el filtro grueso regional (ej. temperatura 65 °C o nivel 15 m)
        if paso % 2 == 0:
            temperatura = 58.5 # Supera umbral grueso máx de 50 °C
        else:
            nivel = 14.2 # Supera umbral grueso máx de 10 m

    elif escenario == 'anomalia_fina':
        # Valor que supera el filtro fino de la estación particular
        if estacion_cfg['nombre'] == 'Los Naranjos':
            temperatura = 34.5 # Umbral fino Los Naranjos máx: 32.0 °C
        else:
            temperatura = 38.0 # Umbral fino Bochalema máx: 36.0 °C

    elif escenario == 'salto_brusco':
        # Salto brusco en temperatura de más de 6 °C respecto al valor base
        temperatura = round(estacion_cfg['temp_base'] + 7.5, 1)

    payload = {
        'simulado': True,
        'tipo_fuente': 'SIMULADOR_PRUEBAS_CORPONOR',
        'id_estacion': estacion_cfg['id_estacion'],
        'estacion': estacion_cfg['nombre'],
        'timestamp': timestamp,
        'nivel_m': nivel,
        'caudal_m3s': caudal_m3s,
        'caudal_ls': caudal_ls,
        'temperatura_c': temperatura,
        'precipitacion_mm': precipitacion,
        'humedad_pct': humedad
    }
    return payload

def main():
    parser = argparse.ArgumentParser(description="Simulador MQTT para pruebas CORPONOR")
    parser.add_argument('--intervalo', type=int, default=5, help="Intervalo en segundos entre envíos (default: 5)")
    parser.add_argument('--repeticiones', type=int, default=10, help="Número de paquetes a enviar (default: 10, 0 para infinito)")
    parser.add_argument('--escenario', type=str, default='normal', choices=['normal', 'lluvia_fuerte', 'anomalia_gruesa', 'anomalia_fina', 'salto_brusco'], help="Escenario de prueba")
    args = parser.parse_args()

    print(f"==================================================")
    print(f" SIMULADOR MQTT CORPONOR - HERRAMIENTA DE PRUEBAS")
    print(f" Conectando a {BROKER_HOST}:{BROKER_PORT}...")
    print(f" Escenario activo: {args.escenario}")
    print(f"==================================================")

    try:
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="corponor_simulador_pruebas")
    except AttributeError:
        client = mqtt.Client(client_id="corponor_simulador_pruebas")

    if BROKER_USER and BROKER_PASSWORD:
        client.username_pw_set(BROKER_USER, BROKER_PASSWORD)

    try:
        client.connect(BROKER_HOST, BROKER_PORT, keepalive=60)
        client.loop_start()
    except Exception as e:
        print(f"Aviso: No se pudo conectar al broker Mosquitto ({e}). Verifique que Mosquitto esté corriendo en {BROKER_HOST}:{BROKER_PORT}")
        return

    cuenta = 0
    try:
        while True:
            cuenta += 1
            for est in ESTACIONES_SIMULADAS:
                payload = generar_medicion(est, args.escenario, cuenta)
                payload_str = json.dumps(payload, ensure_ascii=False)
                client.publish(est['topic'], payload_str, qos=1)
                print(f"[{datetime.now().strftime('%H:%M:%S')}] Publicado en {est['topic']}:")
                print(f"   -> Nivel: {payload['nivel_m']}m | Temp: {payload['temperatura_c']}°C | Precip: {payload['precipitacion_mm']}mm | Hum: {payload['humedad_pct']}%")

            if args.repeticiones > 0 and cuenta >= args.repeticiones:
                print(f"\nSimulación completada con éxito ({cuenta} envíos realizados).")
                break
            time.sleep(args.intervalo)
    except KeyboardInterrupt:
        print("\nSimulador detenido por el usuario.")
    finally:
        client.loop_stop()
        client.disconnect()

if __name__ == '__main__':
    main()
