"""
Comando Django para probar y verificar el envío de alertas y notificaciones por correo electrónico.
Uso:
    python manage.py probar_alerta [--correo corponorprueba@gmail.com] [--estacion "Los Naranjos"] [--variable temperatura_c] [--valor 38.5]
"""

from django.core.management.base import BaseCommand
from django.utils import timezone
from django.conf import settings
from apps.estaciones.models import Estacion
from apps.mediciones.models import Medicion
from apps.calidad.services import CalidadService
from apps.alertas.models import Destinatario, Alerta, AlertaDestinatario
from apps.alertas.services import AlertaService

class Command(BaseCommand):
    help = "Genera una medición fuera de rango de prueba y dispara la alerta por correo electrónico a corponorprueba@gmail.com"

    def add_arguments(self, parser):
        parser.add_argument(
            '--correo',
            type=str,
            default='vilamizarc@gmail.com',
            help='Correo electrónico destino del ingeniero para la prueba (por defecto: vilamizarc@gmail.com)'
        )
        parser.add_argument(
            '--estacion',
            type=str,
            default='Los Naranjos',
            help='Nombre de la estación (por defecto: Los Naranjos)'
        )
        parser.add_argument(
            '--variable',
            type=str,
            default='temperatura_c',
            choices=['temperatura_c', 'nivel_m', 'caudal_m3s', 'precipitacion_mm', 'humedad_pct'],
            help='Variable que excederá el umbral de calidad'
        )
        parser.add_argument(
            '--valor',
            type=float,
            default=38.5,
            help='Valor fuera de rango a registrar (por defecto: 38.5)'
        )

    def handle(self, *args, **options):
        correo = options['correo']
        estacion_nombre = options['estacion']
        var = options['variable']
        valor = options['valor']

        self.stdout.write(self.style.MIGRATE_HEADING("=== PRUEBA DE NOTIFICACIÓN DE EMERGENCIA CORPONOR ==="))
        self.stdout.write(f"Servicio de correo activo (EMAIL_BACKEND): {settings.EMAIL_BACKEND}")
        self.stdout.write(f"Servidor SMTP configurado: {settings.EMAIL_HOST}:{settings.EMAIL_PORT} (TLS: {settings.EMAIL_USE_TLS})")
        self.stdout.write(f"Remitente oficial (FROM): {settings.DEFAULT_FROM_EMAIL}")
        self.stdout.write(f"Destinatario (Ingeniero): {correo}\n")

        # 1. Asegurar o actualizar el destinatario en la base de datos
        nombre = 'Ing. Anderson Villamizar' if correo == 'vilamizarc@gmail.com' else 'Ingeniero Responsable'
        dest, created = Destinatario.objects.update_or_create(
            correo_destinatario=correo,
            defaults={
                'nombre_destinatario': nombre,
                'rol': 'Ingeniero Responsable de Red y Control de Calidad',
                'activo': True
            }
        )
        if not dest.activo:
            dest.activo = True
            dest.save()

        # Desactivar corponorprueba@gmail.com como destinatario receptor si está registrado
        Destinatario.objects.filter(correo_destinatario='corponorprueba@gmail.com').update(activo=False)

        # 2. Obtener la estación
        estacion = Estacion.objects.filter(nombre_estacion__icontains=estacion_nombre).first()
        if not estacion:
            estacion = Estacion.objects.first()
        self.stdout.write(f"Estación seleccionada: {estacion.nombre_estacion} (ID: {estacion.id_estacion})")

        # 3. Preparar valores de medición con el dato fuera de rango
        valores = {
            'nivel_m': 1.45 if var != 'nivel_m' else valor,
            'caudal_m3s': 0.85 if var != 'caudal_m3s' else valor,
            'temperatura_c': 21.0 if var != 'temperatura_c' else valor,
            'precipitacion_mm': 0.0 if var != 'precipitacion_mm' else valor,
            'humedad_pct': 75.0 if var != 'humedad_pct' else valor,
        }

        # 4. Validar calidad mediante CalidadService
        res_calidad = CalidadService.validar_medicion(estacion, valores, [])
        anomalias = res_calidad.get('anomalias', [])

        var_prefix = var.split('_')[0]
        estado_asignado = res_calidad.get(f'estado_{var_prefix}')
        self.stdout.write(f"Estado de calidad asignado a {var}: {estado_asignado}")
        self.stdout.write(f"Anomalías detectadas por el motor de calidad: {len(anomalias)}")

        if not anomalias:
            # Si el valor dado no disparó anomalía, forzar la estructura de anomalía
            anomalia = {
                'variable': var,
                'nombre_variable': var.replace('_', ' ').capitalize(),
                'valor': valor,
                'unidad': '°C' if 'temp' in var else ('m' if 'nivel' in var else ''),
                'motivo': f"Prueba manual: Valor {valor} fuera del rango permitido para {estacion.nombre_estacion}"
            }
            anomalias.append(anomalia)

        # 5. Guardar la medición en PostgreSQL conservando el valor sospechoso
        ahora = timezone.now()
        medicion = Medicion.objects.create(
            id_estacion=estacion,
            fecha_hora=ahora,
            nivel_m=valores['nivel_m'],
            caudal_m3s=valores['caudal_m3s'],
            temperatura_c=valores['temperatura_c'],
            precipitacion_mm=valores['precipitacion_mm'],
            humedad_pct=valores['humedad_pct'],
            estado_nivel=res_calidad.get('estado_nivel', 'Válido'),
            estado_temperatura=res_calidad.get('estado_temperatura', 'Válido'),
            estado_precipitacion=res_calidad.get('estado_precipitacion', 'Válido'),
            estado_humedad=res_calidad.get('estado_humedad', 'Válido')
        )
        self.stdout.write(self.style.SUCCESS(f"Medición guardada en BD [ID: {medicion.id_medicion}] con calidad SOSPECHOSO."))

        # 6. Disparar el envío de alerta
        self.stdout.write("Procesando alerta y enviando notificación...")
        alerta = None
        for anomalia in anomalias:
            alerta = AlertaService.procesar_anomalia(medicion, anomalia, forzar_envio=True)

        if alerta:
            envio = AlertaDestinatario.objects.filter(id_alerta=alerta, id_destinatario=dest).first()
            estado = envio.estado_envio if envio else "DESCONOCIDO"

            if estado == 'ENVIADO':
                self.stdout.write(self.style.SUCCESS(
                    f"\n[OK] ¡Notificación generada y enviada exitosamente!\n"
                    f" - Alerta ID: {alerta.id_alerta}\n"
                    f" - Motivo: {alerta.motivo}\n"
                    f" - Destinatario: {correo}\n"
                    f" - Estado de entrega: {estado}"
                ))
            else:
                self.stdout.write(self.style.WARNING(
                    f"\n[AVISO] Alerta registrada en base de datos pero el despacho SMTP quedó en estado: {estado}\n"
                    f" - Alerta ID: {alerta.id_alerta}\n"
                    f" - Motivo: {alerta.motivo}\n"
                    f" - Destinatario: {correo}\n"
                    f" - Causa común: Si usas Gmail SMTP real, verifica EMAIL_HOST_USER y EMAIL_HOST_PASSWORD en el archivo .env\n"
                    f"   (Requiere una Contraseña de Aplicación de 16 caracteres generada en tu cuenta de Google)."
                ))
        self.stdout.write(self.style.MIGRATE_HEADING("=== FIN DE LA PRUEBA ==="))
