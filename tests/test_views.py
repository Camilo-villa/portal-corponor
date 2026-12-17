"""
Pruebas de Vistas y Endpoints Públicos del Portal CORPONOR.
"""

from datetime import date
from django.test import TestCase, Client
from django.utils import timezone
from apps.estaciones.models import Estacion
from apps.mediciones.models import Medicion

class VistasPortalTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.estacion1 = Estacion.objects.create(
            id_estacion=1,
            nombre_estacion="Los Naranjos",
            tipo_estacion="Hidrometeorológica",
            municipio="Pamplonita",
            latitud=7.437,
            longitud=-72.641,
            fecha_en_linea=date(2024, 1, 15)
        )
        self.estacion2 = Estacion.objects.create(
            id_estacion=2,
            nombre_estacion="Bochalema",
            tipo_estacion="Hidrometeorológica",
            municipio="Bochalema",
            latitud=7.615,
            longitud=-72.648,
            fecha_en_linea=date(2024, 2, 1)
        )

        Medicion.objects.create(
            id_estacion=self.estacion1,
            fecha_hora=timezone.now(),
            nivel_m=1.42,
            caudal_m3s=2.1,
            temperatura_c=19.6,
            precipitacion_mm=2.4,
            humedad_pct=78.0,
            estado_nivel='Válido',
            estado_temperatura='Válido',
            estado_precipitacion='Válido',
            estado_humedad='Válido'
        )

    def test_vistas_principales_publicas(self):
        """Verifica que las vistas públicas carguen correctamente sin requerir autenticación."""
        urls = [
            '/',
            '/mediciones/tiempo-real/',
            f'/mediciones/tiempo-real/?estacion={self.estacion1.id_estacion}',
            f'/estaciones/{self.estacion1.id_estacion}/',
            '/mediciones/historial/',
            f'/mediciones/historial/?estacion={self.estacion1.id_estacion}&variable=nivel_m',
            f'/mediciones/historial/?estacion={self.estacion1.id_estacion}&variable=temperatura_c&periodo=hoy&resolucion=10min',
            f'/mediciones/historial/?estacion={self.estacion1.id_estacion}&variable=precipitacion_mm&periodo=7_dias&resolucion=horaria',
            '/descargas/',
            f'/descargas/?estacion={self.estacion1.id_estacion}',
        ]
        for url in urls:
            res = self.client.get(url)
            self.assertEqual(res.status_code, 200, f"Fallo al cargar vista pública: {url}")

    def test_api_endpoints_json(self):
        """Verifica que todos los endpoints JSON para mapa, gráficas y tiempo real respondan HTTP 200."""
        endpoints = [
            '/estaciones/api/geojson/',
            '/estaciones/api/capas/rios/',
            '/estaciones/api/capas/cuenca/',
            '/estaciones/api/capas/municipios/',
            '/estaciones/api/capas/limite/',
            f'/mediciones/api/grafica/?estacion={self.estacion1.id_estacion}&variable=temperatura_c&periodo=7_dias&resolucion=10min',
            f'/mediciones/api/grafica/?estacion={self.estacion1.id_estacion}&variable=precipitacion_mm&periodo=hoy&resolucion=10min',
            '/mediciones/api/tiempo-real/refresh/',
            '/alertas/api/lista/',
        ]
        for ep in endpoints:
            res = self.client.get(ep)
            self.assertEqual(res.status_code, 200, f"Fallo en endpoint: {ep}")
            self.assertEqual(res['Content-Type'], 'application/json', f"No devolvió JSON: {ep}")
