"""
Servicio de Alertas y Notificaciones por Correo Electrónico.
Maneja:
- Creación de alertas en base de datos
- Filtro de destinatarios activos
- Control de alertas duplicadas (anti-tormenta)
- Envío SMTP seguro con registro de estado (ENVIADO / FALLIDO)
- Resistencia a fallos (la alerta y el dato sospechoso persisten aún si el correo falla)
"""

import logging
from datetime import timedelta
from django.utils import timezone
from django.core.mail import send_mail
from django.conf import settings
from .models import Alerta, Destinatario, AlertaDestinatario

logger = logging.getLogger(__name__)

class AlertaService:
    @staticmethod
    def procesar_anomalia(medicion, anomalia_info, forzar_envio=False):
        """
        Registra una alerta por medición sospechosa y la notifica por correo electrónico.
        
        Args:
            medicion: Objeto Medicion guardado en BD
            anomalia_info: dict con:
                - variable: string (ej. 'temperatura_c')
                - nombre_variable: string (ej. 'Temperatura')
                - valor: float
                - unidad: string (ej. '°C')
                - motivo: string
            forzar_envio: bool (si es True, ignora la ventana anti-duplicados de 30 min para pruebas)
        """
        variable = anomalia_info.get('variable', '')
        motivo = anomalia_info.get('motivo', 'Medición fuera de rango')
        valor = anomalia_info.get('valor', '')
        unidad = anomalia_info.get('unidad', '')
        nombre_var = anomalia_info.get('nombre_variable', variable)
        estacion = medicion.id_estacion

        # 1. Control de duplicados: Verificar si ya existe una alerta activa similar
        # en los últimos 30 minutos para la misma estación y variable
        hace_30_min = timezone.now() - timedelta(minutes=30)
        alerta_reciente = Alerta.objects.filter(
            id_medicion__id_estacion=estacion,
            variable=variable,
            fecha_hora__gte=hace_30_min
        ).first()

        # Creamos el registro de alerta
        alerta = Alerta.objects.create(
            id_medicion=medicion,
            variable=variable,
            motivo=motivo[:200]
        )
        logger.info(f"Alerta registrada [ID {alerta.id_alerta}]: Estación {estacion.nombre_estacion}, Variable: {variable}")

        # Si ya se envió una notificación en los últimos 30 min, se registra la alerta pero se evita saturar el correo
        if alerta_reciente and not forzar_envio:
            logger.info(f"Notificación por correo omitida temporalmente (control anti-duplicados para {estacion.nombre_estacion} - {variable})")
            return alerta

        # 2. Obtener destinatarios activos
        destinatarios_activos = Destinatario.objects.filter(activo=True)
        if not destinatarios_activos.exists():
            logger.warning("No hay destinatarios activos registrados para recibir alertas por correo.")
            # Se registra en alerta_destinatario como PENDIENTE para trazabilidad si existen destinatarios en BD
            for dest_inactivo in Destinatario.objects.all():
                AlertaDestinatario.objects.update_or_create(
                    id_alerta=alerta,
                    id_destinatario=dest_inactivo,
                    defaults={
                        'estado_envio': 'PENDIENTE',
                        'fecha_envio': None,
                        'intentos': 0,
                        'error_detalle': 'Sin destinatarios activos configurados en el sistema.'
                    }
                )
            return alerta

        # 3. Preparar mensaje de correo (Texto plano y versión HTML profesional)
        fecha_hora_str = medicion.fecha_hora.strftime("%d/%m/%Y %H:%M")
        estado_calidad = anomalia_info.get('estado_calidad', 'SOSPECHOSO')
        origen_medicion = 'SIMULACIÓN DE DATOS' if getattr(medicion, 'es_simulado', False) else 'DATO EN TIEMPO REAL'
        min_cfg = anomalia_info.get('umbral_min')
        max_cfg = anomalia_info.get('umbral_max')
        umbrales_str = f"[{min_cfg} a {max_cfg} {unidad}]" if (min_cfg is not None or max_cfg is not None) else "Evaluación por salto brusco / consistencia física"

        # Asunto exacto requerido por el protocolo institucional
        asunto = f"[ALERTA HIDROMETEOROLÓGICA] Dato {estado_calidad.upper()} detectado - {estacion.nombre_estacion}"
        portal_base_url = getattr(settings, 'PORTAL_BASE_URL', 'http://127.0.0.1:8000').rstrip('/')
        url_estacion = f"{portal_base_url}/mediciones/historial/?estacion={estacion.id_estacion}"
        
        cuerpo_mensaje = (
            f"================================================================================\n"
            f"🚨 CORPONOR - SISTEMA DE MONITOREO HIDROMETEOROLÓGICO\n"
            f"NOTIFICACIÓN OFICIAL DE ALERTA: DATO {estado_calidad.upper()}\n"
            f"================================================================================\n\n"
            f"Plataforma:  Portal de Monitoreo Hidrometeorológico CORPONOR\n"
            f"Remitente:   Centro de Monitoreo de Alertas <corponorprueba@gmail.com>\n"
            f"Fecha/Hora:  {fecha_hora_str} (Hora Colombia UTC-5)\n"
            f"Estado:      {estado_calidad.upper()} (Requiere revisión técnica)\n"
            f"Origen:      {origen_medicion}\n\n"
            f"Estimado Ingeniero Responsable,\n\n"
            f"El motor de control de calidad ha detectado un registro con estado {estado_calidad.upper()}\n"
            f"en la red telemétrica de la Cuenca del Río Pamplonita.\n\n"
            f"--------------------------------------------------------------------------------\n"
            f"FICHA TÉCNICA DE LA MEDICIÓN\n"
            f"--------------------------------------------------------------------------------\n"
            f"• Estación:           {estacion.nombre_estacion} (ID: {estacion.id_estacion})\n"
            f"• Municipio / Cuenca: {estacion.municipio or 'Cuenca del Río Pamplonita'}\n"
            f"• Variable Afectada:  {nombre_var}\n"
            f"• Valor Registrado:   {valor} {unidad}\n"
            f"• Estado de Calidad:  {estado_calidad.upper()}\n"
            f"• Motivo Técnico:     {motivo}\n"
            f"• Umbrales Config.:   {umbrales_str}\n"
            f"• Origen del Registro: {origen_medicion}\n"
            f"• Identificador BD:   Medición ID #{medicion.id_medicion} | Alerta ID #{alerta.id_alerta}\n\n"
            f"--------------------------------------------------------------------------------\n"
            f"RECOMENDACIÓN DE REVISIÓN Y PROTOCOLO TÉCNICO\n"
            f"--------------------------------------------------------------------------------\n"
            f"1. Inspección Telemétrica Inmediata:\n"
            f"   Ingresar al portal para revisar la curva histórica y descartar salto artificial.\n"
            f"2. Análisis de Consistencia Espacial:\n"
            f"   Contrastar con los registros de estaciones vecinas en la misma microcuenca.\n"
            f"3. Verificación de Sensores e Instrumentación:\n"
            f"   Confirmar si se trata de un evento hidrometeorológico extremo real o fallo de sensor.\n"
            f"4. Dictamen en Plataforma Oficial:\n"
            f"   Validar o descartar la medición para actualizar los balances hidrológicos.\n\n"
            f"Enlace directo de consulta y validación:\n"
            f"{url_estacion}\n\n"
            f"================================================================================\n"
            f"Corporación Autónoma Regional de la Frontera Nororiental - CORPONOR\n"
            f"Subdirección de Recursos Naturales | Red Telemétrica del Río Pamplonita\n"
            f"Emisión automática desde: corponorprueba@gmail.com\n"
            f"Cúcuta, Norte de Santander, Colombia\n"
            f"================================================================================\n"
        )

        cuerpo_html = f"""
<!DOCTYPE html>
<html lang="es">
<head>
    <meta charset="utf-8">
    <title>Notificación de Alerta CORPONOR</title>
</head>
<body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background-color: #f1f5f9; margin: 0; padding: 24px; color: #1e293b;">
    <div style="max-width: 650px; margin: 0 auto; background: #ffffff; border-radius: 10px; border: 1px solid #cbd5e1; overflow: hidden; box-shadow: 0 10px 15px -3px rgba(0,0,0,0.1);">
        
        <!-- Encabezado Institucional -->
        <div style="background: linear-gradient(135deg, #002b49 0%, #003366 100%); padding: 22px 28px; color: #ffffff; border-bottom: 4px solid {'#dc2626' if estado_calidad == 'Inválido' else '#d97706'};">
            <table style="width: 100%; border-collapse: collapse;">
                <tr>
                    <td>
                        <span style="display: inline-block; background-color: {'#dc2626' if estado_calidad == 'Inválido' else '#d97706'}; color: #ffffff; font-weight: 800; font-size: 11px; padding: 4px 10px; border-radius: 4px; text-transform: uppercase; letter-spacing: 0.8px; margin-bottom: 8px;">
                            CALIDAD DE DATOS &bull; {estado_calidad.upper()}
                        </span>
                        <h1 style="margin: 0; font-size: 20px; font-weight: 800; letter-spacing: -0.3px; line-height: 1.3;">
                            CORPONOR &bull; Sistema de Monitoreo Hidrometeorológico
                        </h1>
                        <p style="margin: 4px 0 0 0; color: #93c5fd; font-size: 12px; letter-spacing: 0.2px;">
                            Red Telemétrica Cuenca del Río Pamplonita &bull; Norte de Santander, Colombia
                        </p>
                    </td>
                </tr>
            </table>
        </div>

        <!-- Banner de Alerta -->
        <div style="background-color: {'#fef2f2' if estado_calidad == 'Inválido' else '#fffbeb'}; border-left: 6px solid {'#dc2626' if estado_calidad == 'Inválido' else '#d97706'}; padding: 16px 24px;">
            <strong style="color: {'#991b1b' if estado_calidad == 'Inválido' else '#92400e'}; font-size: 15px; display: block; font-weight: 800;">
                🚨 ALERTA: REGISTRO {estado_calidad.upper()} DETECTADO
            </strong>
            <span style="color: {'#7f1d1d' if estado_calidad == 'Inválido' else '#78350f'}; font-size: 13px; line-height: 1.4; display: block; margin-top: 3px;">
                Notificación automática emitida por <b>corponorprueba@gmail.com</b> &bull; Origen: <b>{origen_medicion}</b>
            </span>
        </div>

        <!-- Cuerpo del Mensaje -->
        <div style="padding: 26px 28px;">
            
            <p style="margin-top: 0; font-size: 14px; line-height: 1.6; color: #334155;">
                Estimado Ingeniero Responsable,
            </p>
            <p style="font-size: 13.5px; line-height: 1.6; color: #475569;">
                El motor de control de calidad ha catalogado la siguiente medición en la estación <b>{estacion.nombre_estacion}</b> con estado <b style="color: {'#dc2626' if estado_calidad == 'Inválido' else '#d97706'};">{estado_calidad.upper()}</b>. El registro ha sido aislado preventivamente para proteger los balances oficiales.
            </p>

            <!-- Ficha Técnica -->
            <div style="background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 18px 20px; margin: 20px 0;">
                <h3 style="margin: 0 0 14px 0; font-size: 13px; text-transform: uppercase; letter-spacing: 0.6px; color: #003366; font-weight: 800; border-bottom: 2px solid #e2e8f0; padding-bottom: 6px;">
                    Ficha Técnica de la Medición
                </h3>
                <table style="width: 100%; border-collapse: collapse; font-size: 13px; line-height: 1.6;">
                    <tr style="border-bottom: 1px solid #edf2f7;">
                        <td style="padding: 8px 0; color: #64748b; font-weight: 600; width: 38%;">Estación:</td>
                        <td style="padding: 8px 0; color: #003366; font-weight: 700; font-size: 14px;">
                            {estacion.nombre_estacion} <span style="font-weight: 400; color: #64748b;">({estacion.municipio or 'Norte de Santander'})</span>
                        </td>
                    </tr>
                    <tr style="border-bottom: 1px solid #edf2f7;">
                        <td style="padding: 8px 0; color: #64748b; font-weight: 600;">Variable:</td>
                        <td style="padding: 8px 0; color: #1e293b; font-weight: 700;">{nombre_var}</td>
                    </tr>
                    <tr style="border-bottom: 1px solid #edf2f7;">
                        <td style="padding: 8px 0; color: #64748b; font-weight: 600;">Valor Registrado:</td>
                        <td style="padding: 8px 0; color: #dc2626; font-weight: 900; font-size: 20px;">
                            {valor} {unidad}
                        </td>
                    </tr>
                    <tr style="border-bottom: 1px solid #edf2f7;">
                        <td style="padding: 8px 0; color: #64748b; font-weight: 600;">Fecha y Hora:</td>
                        <td style="padding: 8px 0; color: #1e293b; font-weight: 600;">{fecha_hora_str} (Hora Colombia UTC-5)</td>
                    </tr>
                    <tr style="border-bottom: 1px solid #edf2f7;">
                        <td style="padding: 8px 0; color: #64748b; font-weight: 600;">Motivo Técnico:</td>
                        <td style="padding: 8px 0; color: #b91c1c; font-weight: 700;">{motivo}</td>
                    </tr>
                    <tr style="border-bottom: 1px solid #edf2f7;">
                        <td style="padding: 8px 0; color: #64748b; font-weight: 600;">Umbrales Configurados:</td>
                        <td style="padding: 8px 0; color: #1e293b; font-weight: 600;">{umbrales_str}</td>
                    </tr>
                    <tr style="border-bottom: 1px solid #edf2f7;">
                        <td style="padding: 8px 0; color: #64748b; font-weight: 600;">Origen del Dato:</td>
                        <td style="padding: 8px 0; color: #0284c7; font-weight: 700;">{origen_medicion}</td>
                    </tr>
                    <tr>
                        <td style="padding: 8px 0; color: #64748b; font-weight: 600;">Estado de Calidad:</td>
                        <td style="padding: 8px 0;">
                            <span style="background-color: {'#fee2e2' if estado_calidad == 'Inválido' else '#fef3c7'}; color: {'#991b1b' if estado_calidad == 'Inválido' else '#92400e'}; border: 1px solid {'#f87171' if estado_calidad == 'Inválido' else '#fcd34d'}; padding: 4px 10px; border-radius: 9999px; font-weight: 800; font-size: 11px; text-transform: uppercase;">
                                {estado_calidad.upper()} &bull; AISLADO
                            </span>
                        </td>
                    </tr>
                </table>
            </div>

            <!-- Recomendación y Protocolo -->
            <div style="background-color: #eff6ff; border: 1px solid #bfdbfe; border-radius: 8px; padding: 16px 18px; margin-bottom: 24px;">
                <h4 style="margin: 0 0 10px 0; font-size: 13px; color: #1e40af; font-weight: 800; text-transform: uppercase; letter-spacing: 0.5px;">
                    Recomendación y Protocolo de Revisión Técnica:
                </h4>
                <ol style="margin: 0; padding-left: 20px; font-size: 12.5px; color: #1e3a8a; line-height: 1.6;">
                    <li><b>Inspección Telemétrica:</b> Evaluar la continuidad de la serie temporal en el portal de monitoreo.</li>
                    <li><b>Validación Espacial:</b> Comparar el dato con estaciones vecinas en la microcuenca del Río Pamplonita.</li>
                    <li><b>Revisión en Campo:</b> Descartar perturbación en sensor o batería telemétrica si no coincide con evento hidroclimático real.</li>
                    <li><b>Dictamen de Calidad:</b> Confirmar o depurar el registro en la base de datos oficial de CORPONOR.</li>
                </ol>
            </div>

            <!-- Botón de Acción Directa -->
            <div style="text-align: center; margin: 28px 0 10px 0;">
                <a href="{url_estacion}" style="background: linear-gradient(135deg, #003366 0%, #0284c7 100%); color: #ffffff; padding: 13px 28px; text-decoration: none; border-radius: 6px; font-weight: 800; font-size: 14px; display: inline-block; box-shadow: 0 4px 6px -1px rgba(0,0,0,0.15); letter-spacing: 0.3px;">
                    Acceder al Panel de Control de la Estación &rarr;
                </a>
            </div>

        </div>

        <!-- Pie Institucional -->
        <div style="background-color: #f8fafc; padding: 18px 24px; text-align: center; font-size: 11px; color: #64748b; border-top: 1px solid #e2e8f0; line-height: 1.5;">
            <b>Corporación Autónoma Regional de la Frontera Nororiental - CORPONOR</b><br>
            Sistema Telemétrico de Monitoreo Hidrometeorológico &bull; Cuenca Río Pamplonita<br>
            Notificación emitida desde: <a href="mailto:corponorprueba@gmail.com" style="color: #0284c7; text-decoration: none;">corponorprueba@gmail.com</a> &bull; Cúcuta, Norte de Santander
        </div>
    </div>
</body>
</html>
"""

        for dest in destinatarios_activos:
            estado_envio = 'FALLIDO'
            fecha_envio = None
            error_msg = None
            try:
                send_mail(
                    subject=asunto,
                    message=cuerpo_mensaje,
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[dest.correo_destinatario],
                    html_message=cuerpo_html,
                    fail_silently=False,
                )
                estado_envio = 'ENVIADO'
                fecha_envio = timezone.now()
                logger.info(f"Correo de alerta enviado exitosamente a {dest.correo_destinatario}")
            except Exception as e:
                error_msg = str(e)
                logger.error(f"Error al enviar correo de alerta a {dest.correo_destinatario}: {error_msg}")
                estado_envio = 'FALLIDO'
                fecha_envio = timezone.now()

            # Registrar en alerta_destinatario con trazabilidad completa
            try:
                envio_obj = AlertaDestinatario.objects.filter(id_alerta=alerta, id_destinatario=dest).first()
                intentos_count = (envio_obj.intentos + 1) if envio_obj else 1
                AlertaDestinatario.objects.update_or_create(
                    id_alerta=alerta,
                    id_destinatario=dest,
                    defaults={
                        'estado_envio': estado_envio,
                        'fecha_envio': fecha_envio,
                        'intentos': intentos_count,
                        'error_detalle': error_msg
                    }
                )
            except Exception as e:
                logger.error(f"Error guardando registro alerta_destinatario: {e}")

        return alerta

    @staticmethod
    def reintentar_alertas_fallidas():
        """Reintenta el envío de correos pendientes o fallidos."""
        envios_fallidos = AlertaDestinatario.objects.filter(estado_envio__in=['FALLIDO', 'PENDIENTE'])
        total_reintentados = 0
        for envio in envios_fallidos:
            alerta = envio.id_alerta
            dest = envio.id_destinatario
            medicion = alerta.id_medicion
            estacion = medicion.id_estacion
            
            asunto = f"[REINTENTO ALERTA] {alerta.variable} - {estacion.nombre_estacion}"
            cuerpo = f"REINTENTO DE NOTIFICACIÓN CORPONOR\nEstación: {estacion.nombre_estacion}\nVariable: {alerta.variable}\nMotivo: {alerta.motivo}\nFecha: {medicion.fecha_hora}"
            envio.intentos = (envio.intentos or 0) + 1
            try:
                send_mail(asunto, cuerpo, settings.DEFAULT_FROM_EMAIL, [dest.correo_destinatario], fail_silently=False)
                envio.estado_envio = 'ENVIADO'
                envio.fecha_envio = timezone.now()
                envio.error_detalle = None
                envio.save()
                total_reintentados += 1
            except Exception as e:
                envio.estado_envio = 'FALLIDO'
                envio.error_detalle = str(e)
                envio.save()
                logger.error(f"Fallo en reintento para {dest.correo_destinatario}: {e}")
        return total_reintentados
