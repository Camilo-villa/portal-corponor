"""
Punto de entrada para el servicio MQTT CORPONOR.
Ejecuta el cliente MQTT en un proceso independiente de Django.
"""

from mqtt_service.mqtt_client import CorponorMQTTClient

if __name__ == '__main__':
    cliente = CorponorMQTTClient()
    cliente.iniciar()
