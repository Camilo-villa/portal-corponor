"""
Comando Django para inicializar el catálogo de estaciones, umbrales y destinatarios en la BD PostgreSQL.
Ejecución: python manage.py inicializar_portal [--sembrar-mediciones]
"""

from datetime import datetime, date, timedelta
import random
from django.core.management.base import BaseCommand
from django.utils import timezone
from apps.estaciones.models import Estacion
from apps.calidad.models import Umbral
from apps.calidad.services import CalidadService
from apps.alertas.models import Destinatario
from apps.mediciones.models import Medicion

class Command(BaseCommand):
    help = "Inicializa las estaciones Los Naranjos y Bochalema, sus umbrales de calidad y destinatarios."

    def add_arguments(self, parser):
        parser.add_argument(
            '--sembrar-mediciones',
            action='store_true',
            help='Genera mediciones de los últimos 7 días con intervalos de 10 min para demostración.'
        )

    def handle(self, *args, **options):
        self.stdout.write(self.style.MIGRATE_HEADING("=== Inicializando Portal Hidrometeorológico CORPONOR ==="))

        # 1. Estaciones Los Naranjos y Bochalema
        naranjos, created_n = Estacion.objects.get_or_create(
            nombre_estacion="Los Naranjos",
            defaults={
                'tipo_estacion': 'Hidrometeorológica',
                'municipio': 'Pamplonita',
                'latitud': 7.4370,
                'longitud': -72.6410,
                'fecha_en_linea': date(2024, 1, 15)
            }
        )
        if created_n:
            self.stdout.write(self.style.SUCCESS(f"Estación creada: {naranjos.nombre_estacion}"))
        else:
            self.stdout.write(f"Estación existente: {naranjos.nombre_estacion}")

        bochalema, created_b = Estacion.objects.get_or_create(
            nombre_estacion="Bochalema",
            defaults={
                'tipo_estacion': 'Hidrometeorológica',
                'municipio': 'Bochalema',
                'latitud': 7.6150,
                'longitud': -72.6480,
                'fecha_en_linea': date(2024, 2, 1)
            }
        )
        if created_b:
            self.stdout.write(self.style.SUCCESS(f"Estación creada: {bochalema.nombre_estacion}"))
        else:
            self.stdout.write(f"Estación existente: {bochalema.nombre_estacion}")

        # 2. Umbrales de Calidad (Filtro Fino)
        umbrales_data = [
            # Los Naranjos
            (naranjos, 'temperatura_c', 'fino', 5.0, 32.0, True),
            (naranjos, 'nivel_m', 'fino', 0.3, 4.5, False),
            (naranjos, 'precipitacion_mm', 'fino', 0.0, 50.0, False),
            (naranjos, 'humedad_pct', 'fino', 20.0, 100.0, False),
            
            # Bochalema
            (bochalema, 'temperatura_c', 'fino', 12.0, 36.0, True),
            (bochalema, 'nivel_m', 'fino', 0.4, 5.0, False),
            (bochalema, 'precipitacion_mm', 'fino', 0.0, 50.0, False),
            (bochalema, 'humedad_pct', 'fino', 20.0, 100.0, False),
        ]

        for est, var, tipo, val_min, val_max, salto in umbrales_data:
            u, created = Umbral.objects.get_or_create(
                id_estacion=est,
                variable=var,
                tipo_filtro=tipo,
                defaults={
                    'valor_minimo': val_min,
                    'valor_maximo': val_max,
                    'aplica_salto_brusco': salto
                }
            )
            if created:
                self.stdout.write(f"  Umbral configurado: {est.nombre_estacion} - {var} [{val_min} - {val_max}]")

        # 3. Destinatario de Alertas
        dest, created_d = Destinatario.objects.get_or_create(
            correo_destinatario="corponorprueba@gmail.com",
            defaults={
                'nombre_destinatario': 'Ingeniero Responsable CORPONOR',
                'rol': 'Control de Calidad Hidrometeorológico',
                'activo': True
            }
        )
        if created_d:
            self.stdout.write(self.style.SUCCESS(f"Destinatario registrado: {dest.correo_destinatario}"))
        else:
            dest.activo = True
            dest.save()
            self.stdout.write(f"Destinatario existente: {dest.correo_destinatario}")

        # 4. Sembrar mediciones si se solicita
        if options['sembrar_mediciones']:
            self.stdout.write(self.style.MIGRATE_LABEL("Sembrando mediciones cada 10 minutos para los últimos 7 días..."))
            ahora = timezone.localtime(timezone.now())
            hace_7_dias = ahora - timedelta(days=7)
            
            mediciones_creadas = 0
            for est, base_nivel, base_temp in [(naranjos, 1.40, 19.5), (bochalema, 1.65, 23.0)]:
                tiempo_cursor = hace_7_dias
                registros_previos = []
                while tiempo_cursor <= ahora:
                    # Generar pequeñas variaciones diurnas
                    hora = tiempo_cursor.hour
                    factor_diurno = 3.0 * ((hora - 6) / 12.0) if 6 <= hora <= 18 else -1.5
                    temp = round(base_temp + factor_diurno + random.uniform(-0.6, 0.6), 1)
                    nivel = round(base_nivel + random.uniform(-0.05, 0.05), 2)
                    precip = round(random.uniform(0.2, 2.8) if hora in [14, 15, 16, 17] else random.uniform(0.1, 1.2), 1)
                    hum = round(min(100.0, max(30.0, 78.0 - (factor_diurno * 3) + random.uniform(-2, 2))), 0)
                    caudal = round(1.5 * (nivel ** 1.6), 3)

                    # Simular 2 anomalías para demostración visual de control de calidad
                    if est == naranjos and tiempo_cursor.day == ahora.day and tiempo_cursor.hour == 10 and tiempo_cursor.minute == 20:
                        temp = 31.8 # Se muestra en rojo como sospechoso (tal como en Mockup 2!)

                    # Validar con el servicio de calidad
                    valores_dict = {
                        'nivel_m': nivel,
                        'caudal_m3s': caudal,
                        'temperatura_c': temp,
                        'precipitacion_mm': precip,
                        'humedad_pct': hum,
                    }
                    res_calidad = CalidadService.validar_medicion(est, valores_dict, registros_previos)

                    # Crear medición si no existe en ese timestamp
                    m, cre = Medicion.objects.get_or_create(
                        id_estacion=est,
                        fecha_hora=tiempo_cursor,
                        defaults={
                            'nivel_m': nivel,
                            'caudal_m3s': caudal,
                            'temperatura_c': temp,
                            'precipitacion_mm': precip,
                            'humedad_pct': hum,
                            'estado_nivel': res_calidad['estado_nivel'],
                            'estado_temperatura': res_calidad['estado_temperatura'],
                            'estado_precipitacion': res_calidad['estado_precipitacion'],
                            'estado_humedad': res_calidad['estado_humedad'],
                        }
                    )
                    if cre:
                        mediciones_creadas += 1
                        registros_previos.insert(0, m)
                        if len(registros_previos) > 10:
                            registros_previos.pop()

                    tiempo_cursor += timedelta(minutes=10)

            self.stdout.write(self.style.SUCCESS(f"Se sembraron {mediciones_creadas} mediciones exitosamente."))

        self.stdout.write(self.style.SUCCESS("=== Inicialización completada con éxito ==="))
