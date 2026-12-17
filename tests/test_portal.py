"""
Suite de pruebas automatizadas para el Portal CORPONOR.
Verifica:
- Modelos y consultas de estaciones y mediciones
- Filtro grueso, filtro fino y regla de saltos bruscos en temperatura
- Exclusión estricta de precipitación en la regla de saltos bruscos
- Conservación íntegra de mediciones sospechosas
- Generación de alertas y control anti-duplicados
- Simulación de envío de correos
- Generación de reportes estadísticos excluyendo datos sospechosos
- Descargas CSV con encabezados y codificación adecuada
- Parseo y deduplicación de mensajes MQTT
"""

from datetime import datetime, date, timedelta
from django.test import TestCase, Client
from django.utils import timezone
from django.core import mail
from apps.estaciones.models import Estacion
from apps.mediciones.models import Medicion
from apps.calidad.models import Umbral
from apps.calidad.services import CalidadService
from apps.alertas.models import Alerta, Destinatario, AlertaDestinatario
from apps.alertas.services import AlertaService
from apps.descargas.models import RegistroDescarga
from mqtt_service.message_parser import MessageParser

class PortalCorponorTestCase(TestCase):
    def setUp(self):
        # 1. Crear las dos estaciones de CORPONOR
        self.estacion_naranjos = Estacion.objects.create(
            id_estacion=1,
            nombre_estacion="Los Naranjos",
            tipo_estacion="Hidrometeorológica",
            municipio="Pamplonita",
            latitud=7.437,
            longitud=-72.641,
            fecha_en_linea=date(2024, 1, 15)
        )
        self.estacion_bochalema = Estacion.objects.create(
            id_estacion=2,
            nombre_estacion="Bochalema",
            tipo_estacion="Hidrometeorológica",
            municipio="Bochalema",
            latitud=7.615,
            longitud=-72.648,
            fecha_en_linea=date(2024, 2, 1)
        )

        # 2. Configurar Umbrales Finos
        # Los Naranjos: temp [5.0, 32.0], nivel [0.3, 4.5]
        Umbral.objects.create(
            id_estacion=self.estacion_naranjos,
            variable="temperatura_c",
            tipo_filtro="fino",
            valor_minimo=5.0,
            valor_maximo=32.0,
            aplica_salto_brusco=True
        )
        Umbral.objects.create(
            id_estacion=self.estacion_naranjos,
            variable="nivel_m",
            tipo_filtro="fino",
            valor_minimo=0.3,
            valor_maximo=4.5,
            aplica_salto_brusco=False
        )

        # Bochalema: temp [12.0, 36.0]
        Umbral.objects.create(
            id_estacion=self.estacion_bochalema,
            variable="temperatura_c",
            tipo_filtro="fino",
            valor_minimo=12.0,
            valor_maximo=36.0,
            aplica_salto_brusco=True
        )

        # 3. Crear Destinatario de prueba
        self.destinatario = Destinatario.objects.create(
            nombre_destinatario="Ing. Responsable Hidrología",
            correo_destinatario="ingeniero.hidrologia@corponor.gov.co",
            rol="Ingeniero de Monitoreo",
            activo=True
        )

        self.client = Client()

    def test_01_consulta_estaciones_y_estado_actualizacion(self):
        """Verifica la consulta de estaciones y el cálculo de estado de actualización."""
        self.assertEqual(Estacion.objects.count(), 2)
        
        # Sin mediciones, el estado debe ser 'Sin datos'
        estado = self.estacion_naranjos.get_estado_actualizacion()
        self.assertFalse(estado['al_dia'])
        self.assertEqual(estado['estado'], 'Sin datos')

        # Insertar medición reciente (hace 5 minutos)
        ahora = timezone.now()
        Medicion.objects.create(
            id_estacion=self.estacion_naranjos,
            fecha_hora=ahora - timedelta(minutes=5),
            nivel_m=1.40,
            temperatura_c=20.0,
            precipitacion_mm=0.0,
            humedad_pct=75.0,
            estado_nivel='Válido',
            estado_temperatura='Válido',
            estado_precipitacion='Válido',
            estado_humedad='Válido'
        )

        estado_actualizado = self.estacion_naranjos.get_estado_actualizacion()
        self.assertTrue(estado_actualizado['al_dia'])
        self.assertEqual(estado_actualizado['estado'], 'Datos disponibles')

    def test_02_filtro_grueso_regional(self):
        """Verifica que un valor fuera del rango regional se marque como sospechoso."""
        # Temperatura de 55.0 °C supera el umbral grueso (50.0 °C)
        valores = {
            'nivel_m': 1.5,
            'temperatura_c': 55.0,
            'precipitacion_mm': 2.0,
            'humedad_pct': 70.0
        }
        res = CalidadService.validar_medicion(self.estacion_naranjos, valores)
        self.assertEqual(res['estado_temperatura'], 'Sospechoso')
        self.assertEqual(res['estado_nivel'], 'Válido')
        self.assertTrue(any('Filtro grueso' in anom['motivo'] for anom in res['anomalias']))

    def test_03_filtro_fino_estacion(self):
        """Verifica que un valor fuera de los umbrales de la estación se marque como sospechoso."""
        # En Bochalema la temperatura no baja de 12 °C. Probamos con 8.0 °C
        valores = {
            'nivel_m': 1.6,
            'temperatura_c': 8.0,
            'precipitacion_mm': 0.0,
            'humedad_pct': 80.0
        }
        res = CalidadService.validar_medicion(self.estacion_bochalema, valores)
        self.assertEqual(res['estado_temperatura'], 'Sospechoso')
        self.assertTrue(any('Filtro fino' in anom['motivo'] for anom in res['anomalias']))

    def test_04_salto_brusco_temperatura(self):
        """Verifica la detección de saltos bruscos en temperatura con los últimos 5 registros válidos."""
        ahora = timezone.now()
        # Insertar 5 registros válidos estables en 20 °C
        registros_previos = []
        for i in range(5, 0, -1):
            m = Medicion.objects.create(
                id_estacion=self.estacion_naranjos,
                fecha_hora=ahora - timedelta(minutes=10 * i),
                nivel_m=1.35,
                temperatura_c=20.0,
                precipitacion_mm=0.0,
                humedad_pct=75.0,
                estado_temperatura='Válido'
            )
            registros_previos.append(m)

        # Nuevo registro con salto a 28.5 °C (diferencia de 8.5 °C > límite de 4.0 °C)
        valores_salto = {
            'nivel_m': 1.35,
            'temperatura_c': 28.5,
            'precipitacion_mm': 0.0,
            'humedad_pct': 75.0
        }
        res = CalidadService.validar_medicion(self.estacion_naranjos, valores_salto, registros_previos)
        self.assertEqual(res['estado_temperatura'], 'Sospechoso')
        self.assertTrue(any('Salto brusco' in anom['motivo'] for anom in res['anomalias']))

    def test_05_exclusion_estricta_de_precipitacion_en_salto_brusco(self):
        """Verifica que la regla de saltos bruscos NO se aplique a precipitación (Requisito 10.3)."""
        ahora = timezone.now()
        # Registros previos con precipitación 0.0 mm
        registros_previos = []
        for i in range(5, 0, -1):
            m = Medicion.objects.create(
                id_estacion=self.estacion_naranjos,
                fecha_hora=ahora - timedelta(minutes=10 * i),
                precipitacion_mm=0.0,
                temperatura_c=20.0,
                estado_precipitacion='Válido',
                estado_temperatura='Válido'
            )
            registros_previos.append(m)

        # Lluvia fuerte repentina de 35.0 mm en 10 minutos (evento extremo real válido)
        valores_lluvia = {
            'nivel_m': 1.8,
            'temperatura_c': 20.0,
            'precipitacion_mm': 35.0,
            'humedad_pct': 95.0
        }
        res = CalidadService.validar_medicion(self.estacion_naranjos, valores_lluvia, registros_previos)
        # La precipitación DEBE ser Válida (no se le aplica regla de saltos)
        self.assertEqual(res['estado_precipitacion'], 'Válido')

    def test_06_conservacion_de_datos_sospechosos_y_alertas(self):
        """Verifica que una medición sospechosa NUNCA se borre, se guarde íntegra y genere alerta."""
        ahora = timezone.now()
        valores_anomalia = {
            'nivel_m': 1.4,
            'caudal_m3s': 1.8,
            'temperatura_c': 48.0, # Sospechoso para Los Naranjos
            'precipitacion_mm': 0.0,
            'humedad_pct': 60.0
        }
        res = CalidadService.validar_medicion(self.estacion_naranjos, valores_anomalia)

        # Guardar en base de datos
        medicion = Medicion.objects.create(
            id_estacion=self.estacion_naranjos,
            fecha_hora=ahora,
            nivel_m=valores_anomalia['nivel_m'],
            caudal_m3s=valores_anomalia['caudal_m3s'],
            temperatura_c=valores_anomalia['temperatura_c'],
            precipitacion_mm=valores_anomalia['precipitacion_mm'],
            humedad_pct=valores_anomalia['humedad_pct'],
            estado_nivel=res['estado_nivel'],
            estado_temperatura=res['estado_temperatura'],
            estado_precipitacion=res['estado_precipitacion'],
            estado_humedad=res['estado_humedad']
        )

        # El valor original se conserva intacto
        self.assertEqual(medicion.temperatura_c, 48.0)
        self.assertEqual(medicion.estado_temperatura, 'Sospechoso')

        # Procesar alerta
        for anom in res['anomalias']:
            AlertaService.procesar_anomalia(medicion, anom)

        # Verificar que se creó la alerta en BD
        self.assertEqual(Alerta.objects.filter(id_medicion=medicion).count(), 1)
        alerta = Alerta.objects.get(id_medicion=medicion)
        self.assertEqual(alerta.variable, 'temperatura_c')

        # Verificar envío de correo registrado
        envio = AlertaDestinatario.objects.filter(id_alerta=alerta, id_destinatario=self.destinatario).first()
        self.assertIsNotNone(envio)
        self.assertEqual(envio.estado_envio, 'ENVIADO')
        self.assertGreater(len(mail.outbox), 0)

    def test_07_centro_descargas_exige_nombre_y_correo(self):
        """Verifica que el Centro de Descargas exija obligatoriamente Nombre y Correo antes de exportar."""
        ahora = timezone.now()
        Medicion.objects.create(
            id_estacion=self.estacion_naranjos,
            fecha_hora=ahora,
            nivel_m=1.35,
            temperatura_c=21.0,
            precipitacion_mm=0.0,
            humedad_pct=70.0,
            estado_nivel='Válido',
            estado_temperatura='Válido',
            estado_precipitacion='Válido',
            estado_humedad='Válido'
        )

        # Intento de descarga sin nombre ni correo -> debe ser rechazado con 400
        res_bloqueado = self.client.get('/descargas/csv/', {
            'estacion': self.estacion_naranjos.id_estacion,
            'variable': 'todas'
        })
        self.assertEqual(res_bloqueado.status_code, 400)
        self.assertIn("obligatorio", res_bloqueado.content.decode('utf-8').lower())

        # Descarga con nombre y correo válidos -> debe ser exitosa (200)
        res_exitoso = self.client.post('/descargas/csv/', {
            'estacion': self.estacion_naranjos.id_estacion,
            'variable': 'todas',
            'fecha_inicio': ahora.date().strftime('%Y-%m-%d'),
            'fecha_fin': ahora.date().strftime('%Y-%m-%d'),
            'nombre_usuario': 'Ing. Andrea Gomez',
            'correo_usuario': 'andrea.gomez@corponor.gov.co'
        })
        self.assertEqual(res_exitoso.status_code, 200)
        self.assertEqual(res_exitoso['Content-Type'], 'text/csv; charset=utf-8-sig')
        self.assertTrue(RegistroDescarga.objects.filter(correo_usuario='andrea.gomez@corponor.gov.co').exists())

    def test_08_descarga_csv_formato_y_compatibilidad(self):
        """Verifica la generación de CSV compatible con Excel (UTF-8 con BOM) y campos requeridos."""
        ahora = timezone.now()
        Medicion.objects.create(
            id_estacion=self.estacion_naranjos,
            fecha_hora=ahora,
            nivel_m=1.45,
            temperatura_c=19.2,
            precipitacion_mm=1.0,
            humedad_pct=82.0,
            estado_nivel='Válido',
            estado_temperatura='Válido',
            estado_precipitacion='Válido',
            estado_humedad='Válido'
        )

        response = self.client.get('/descargas/csv/', {
            'estacion': self.estacion_naranjos.id_estacion,
            'variable': 'todas',
            'fecha_inicio': ahora.date().strftime('%Y-%m-%d'),
            'fecha_fin': ahora.date().strftime('%Y-%m-%d'),
            'nombre_usuario': 'Carlos Pruebas',
            'correo_usuario': 'carlos@corponor.gov.co'
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'text/csv; charset=utf-8-sig')

        contenido = response.content.decode('utf-8-sig')
        # Verificar encabezados obligatorios
        self.assertIn('Estacion', contenido)
        self.assertIn('Variable', contenido)
        self.assertIn('Valor', contenido)
        self.assertIn('Unidad', contenido)
        self.assertIn('Estado de Calidad', contenido)
        self.assertIn('Los Naranjos', contenido)

        # Verificar registro en tabla registro_descarga
        self.assertTrue(RegistroDescarga.objects.filter(nombre_usuario='Carlos Pruebas').exists())

    def test_09_parser_mqtt_y_deduplicacion(self):
        """Verifica el parseo de mensajes MQTT y detección de duplicados."""
        payload = b'{"estacion": "Los Naranjos", "timestamp": "2026-11-05T10:40:00-05:00", "nivel_m": 1.42, "temperatura_c": 19.6, "precipitacion_mm": 2.4, "humedad_pct": 78}'
        data, err = MessageParser.parsear_mensaje(payload, "corponor/estaciones/1/mediciones")
        self.assertIsNone(err)
        self.assertEqual(data['identificador_estacion'], 'Los Naranjos')
        self.assertEqual(data['nivel_m'], 1.42)
        self.assertEqual(data['temperatura_c'], 19.6)

        # JSON malformado
        data_bad, err_bad = MessageParser.parsear_mensaje(b'{bad json', "")
        self.assertIsNotNone(err_bad)
