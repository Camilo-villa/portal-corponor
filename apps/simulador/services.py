"""
Servicio del Motor de Simulación y Generación de Datos Hidrometeorológicos CORPONOR.
Ejecuta la generación autónoma de mediciones cada 10 minutos para las estaciones
Los Naranjos y Bochalema, validación de calidad y disparo de alertas automáticas por correo.
"""

import math
import random
import logging
import threading
from datetime import timedelta
from django.utils import timezone
from django.db import transaction

from apps.estaciones.models import Estacion
from apps.mediciones.models import Medicion
from apps.calidad.services import CalidadService
from apps.alertas.services import AlertaService
from apps.calidad.models import Umbral

logger = logging.getLogger(__name__)

# Candado de concurrencia para evitar ejecuciones simultáneas
_ciclo_lock = threading.Lock()

# Parámetros base por estación para condiciones hidrológicas y térmicas normales
CONFIG_ESTACIONES = {
    'Bochalema': {
        'nivel_base': 1.60,
        'nivel_min_norm': 0.8,
        'nivel_max_norm': 2.8,
        'temp_media': 23.0,
        'temp_amplitud': 6.5,
        'hora_pico_temp': 14.0,
    },
    'Los Naranjos': {
        'nivel_base': 1.50,
        'nivel_min_norm': 0.7,
        'nivel_max_norm': 2.6,
        'temp_media': 21.0,
        'temp_amplitud': 5.5,
        'hora_pico_temp': 14.0,
    }
}


def _generar_valores_normales(estacion, fecha_hora, ultimo_valido=None):
    """
    Genera valores hidrometeorológicos continuos, realistas y coherentes
    siguiendo caminata aleatoria suave y ciclo diario térmico.
    """
    cfg = CONFIG_ESTACIONES.get(estacion.nombre_estacion, {
        'nivel_base': 1.55,
        'nivel_min_norm': 0.8,
        'nivel_max_norm': 2.7,
        'temp_media': 22.0,
        'temp_amplitud': 6.0,
        'hora_pico_temp': 14.0,
    })

    # 1. NIVEL (m): Fluctuaciones progresivas suaves respecto al anterior
    if ultimo_valido and ultimo_valido.nivel_m is not None:
        delta = random.gauss(0.0, 0.015)
        # Fuerza restauradora hacia el nivel base para evitar divergencias
        tendencia_retorno = (cfg['nivel_base'] - ultimo_valido.nivel_m) * 0.05
        nivel_m = round(ultimo_valido.nivel_m + delta + tendencia_retorno, 2)
        nivel_m = max(cfg['nivel_min_norm'], min(cfg['nivel_max_norm'], nivel_m))
    else:
        nivel_m = round(cfg['nivel_base'] + random.uniform(-0.1, 0.1), 2)

    # 2. CAUDAL (m3/s): Correlación hidráulica Q = a * h^b (Río Pamplonita)
    # Q(m3/s) ~ 1.5 * (nivel)^1.6 con ligera varianza de aforo (+/- 2%)
    factor_variacion = random.uniform(0.98, 1.02)
    caudal_m3s = round(1.5 * (nivel_m ** 1.6) * factor_variacion, 2)

    # 3. TEMPERATURA (°C): Curva térmica diurna suave según la hora de Colombia
    hora_float = fecha_hora.hour + (fecha_hora.minute / 60.0)
    # Seno con pico alrededor de las 14:00 (2:00 PM) y mínimo a las 05:00 AM
    angulo = (hora_float - (cfg['hora_pico_temp'] - 6.0)) * (2.0 * math.pi / 24.0)
    temp_teorica = cfg['temp_media'] + cfg['temp_amplitud'] * math.sin(angulo)
    ruido_termico = random.gauss(0.0, 0.35)
    temperatura_c = round(temp_teorica + ruido_termico, 1)

    # 4. PRECIPITACIÓN (mm en 10 min): Variación continua realista para generar datos en cada ciclo
    base_lluvia = 0.4 + 0.8 * max(0.0, math.sin((hora_float - 10.0) * math.pi / 12.0))
    if ultimo_valido and ultimo_valido.precipitacion_mm is not None:
        tendencia_lluvia = (base_lluvia - ultimo_valido.precipitacion_mm) * 0.35
        delta_lluvia = random.gauss(0.0, 0.35)
        precipitacion_mm = round(max(0.1, min(12.0, ultimo_valido.precipitacion_mm + tendencia_lluvia + delta_lluvia)), 1)
    else:
        precipitacion_mm = round(max(0.1, base_lluvia + random.uniform(0.1, 1.8)), 1)

    # 5. HUMEDAD (%): Inversamente correlacionada con temperatura y proporcional a lluvia
    humedad_base = 100.0 - (temperatura_c - 12.0) * 2.8
    if precipitacion_mm > 0:
        humedad_base += min(18.0, precipitacion_mm * 3.0)
    ruido_hum = random.gauss(0.0, 2.0)
    humedad_pct = round(max(35.0, min(95.0, humedad_base + ruido_hum)), 1)

    return {
        'nivel_m': nivel_m,
        'caudal_m3s': caudal_m3s,
        'temperatura_c': temperatura_c,
        'precipitacion_mm': precipitacion_mm,
        'humedad_pct': humedad_pct
    }


def _aplicar_anomalia_controlada(estacion, valores, escenario=None):
    """
    Aplica una alteración anómala controlada sobre UNA sola variable para poner a prueba
    el motor de control de calidad y disparar la alerta por correo.
    Escenarios:
      1: Sobre umbral máximo
      2: Bajo umbral mínimo
      3: Salto brusco térmico
      4: Humedad extrema inconsistente
    """
    umbrales = {u.variable: u for u in Umbral.objects.filter(id_estacion=estacion, tipo_filtro='fino')}
    
    if not escenario:
        escenario = random.choice([1, 2, 3, 4])

    logger.warning(f"Inyectando anomalía controlada (Escenario {escenario}) en estación {estacion.nombre_estacion}")

    if escenario == 1:
        # Sobre umbral máximo (Temperatura o Nivel)
        var = random.choice(['temperatura_c', 'nivel_m'])
        if var == 'temperatura_c':
            u_max = umbrales.get('temperatura_c').valor_maximo if umbrales.get('temperatura_c') else 35.0
            valores['temperatura_c'] = round(u_max + random.uniform(1.8, 4.5), 1)
        else:
            u_max = umbrales.get('nivel_m').valor_maximo if umbrales.get('nivel_m') else 4.5
            valores['nivel_m'] = round(u_max + random.uniform(0.3, 0.9), 2)
            valores['caudal_m3s'] = round(1.5 * (valores['nivel_m'] ** 1.6), 2)

    elif escenario == 2:
        # Bajo umbral mínimo
        var = random.choice(['temperatura_c', 'nivel_m'])
        if var == 'temperatura_c':
            u_min = umbrales.get('temperatura_c').valor_minimo if umbrales.get('temperatura_c') else 10.0
            valores['temperatura_c'] = round(max(0.5, u_min - random.uniform(2.0, 5.0)), 1)
        else:
            u_min = umbrales.get('nivel_m').valor_minimo if umbrales.get('nivel_m') else 0.4
            valores['nivel_m'] = round(max(0.05, u_min - random.uniform(0.15, 0.3)), 2)
            valores['caudal_m3s'] = round(1.5 * (valores['nivel_m'] ** 1.6), 2)

    elif escenario == 3:
        # Salto brusco en temperatura (+/- 5.5°C a 7.5°C)
        signo = 1 if valores['temperatura_c'] < 25.0 else -1
        valores['temperatura_c'] = round(valores['temperatura_c'] + signo * random.uniform(5.2, 7.5), 1)

    elif escenario == 4:
        # Humedad inconsistente/extrema
        valores['humedad_pct'] = round(random.choice([8.0, 108.5]), 1)

    return valores


def ejecutar_ciclo(probabilidad_anomalia=0.10, forzar_anomalia_estacion=None, escenario_anomalia=None):
    """
    Ejecuta un ciclo completo de generación de datos para todas las estaciones:
    1. Genera mediciones coherentes con timestamp actual (UTC-5 Colombia).
    2. Valida mediante CalidadService.
    3. Guarda en Medicion con origen='SIMULACION'.
    4. Si hay anomalías (Sospechoso o Inválido), invoca AlertaService para
       enviar correo a los ingenieros responsables.
    
    Retorna un diccionario con el resumen de la ejecución.
    """
    if not _ciclo_lock.acquire(blocking=False):
        logger.warning("Ciclo de simulación omitido: ya hay una ejecución en progreso.")
        return {'estado': 'bloqueado', 'mensaje': 'Ejecución en progreso'}

    try:
        ahora_local = timezone.localtime(timezone.now())
        ahora = timezone.now()
        estaciones = Estacion.objects.all().order_by('id_estacion')
        if not estaciones.exists():
            logger.warning("No hay estaciones configuradas en la base de datos.")
            return {'estado': 'sin_estaciones', 'registros_creados': 0}

        # Determinar si este ciclo generará una anomalía controlada
        toca_anomalia = (random.random() < probabilidad_anomalia) or (forzar_anomalia_estacion is not None)
        estacion_afectada = None
        if toca_anomalia:
            if forzar_anomalia_estacion:
                estacion_afectada = estaciones.filter(nombre_estacion__icontains=forzar_anomalia_estacion).first()
            if not estacion_afectada:
                estacion_afectada = random.choice(list(estaciones))

        resumen = {
            'fecha_hora': ahora,
            'mediciones_creadas': 0,
            'anomalias_detectadas': 0,
            'alertas_enviadas': 0,
            'detalles': []
        }

        for estacion in estaciones:
            try:
                # Evitar registros duplicados para la misma estación en el mismo minuto
                medicion_existente = Medicion.objects.filter(
                    id_estacion=estacion,
                    fecha_hora__year=ahora.year,
                    fecha_hora__month=ahora.month,
                    fecha_hora__day=ahora.day,
                    fecha_hora__hour=ahora.hour,
                    fecha_hora__minute=ahora.minute
                ).first()

                if medicion_existente:
                    logger.info(f"Registro ya existente para {estacion.nombre_estacion} en el minuto actual. Omitiendo duplicado.")
                    continue

                # Obtener los últimos registros válidos de la estación para continuidad
                ultimos_validos = list(
                    Medicion.objects.filter(id_estacion=estacion)
                    .order_by('-fecha_hora')[:10]
                )
                ultimo_valido = ultimos_validos[0] if ultimos_validos else None

                # Generar valores realistas usando hora local de Colombia
                valores = _generar_valores_normales(estacion, ahora_local, ultimo_valido)

                # Si corresponde inyectar anomalía a esta estación
                if toca_anomalia and estacion == estacion_afectada:
                    valores = _aplicar_anomalia_controlada(estacion, valores, escenario_anomalia)

                # Control de calidad estricto reutilizando CalidadService
                validacion = CalidadService.validar_medicion(estacion, valores, ultimos_validos)

                # Guardar medición con origen='SIMULACION'
                with transaction.atomic():
                    medicion = Medicion.objects.create(
                        id_estacion=estacion,
                        fecha_hora=ahora,
                        nivel_m=valores['nivel_m'],
                        caudal_m3s=valores['caudal_m3s'],
                        temperatura_c=valores['temperatura_c'],
                        precipitacion_mm=valores['precipitacion_mm'],
                        humedad_pct=valores['humedad_pct'],
                        estado_nivel=validacion.get('estado_nivel', 'Válido'),
                        estado_temperatura=validacion.get('estado_temperatura', 'Válido'),
                        estado_precipitacion=validacion.get('estado_precipitacion', 'Válido'),
                        estado_humedad=validacion.get('estado_humedad', 'Válido'),
                        origen='SIMULACION'
                    )

                resumen['mediciones_creadas'] += 1

                # Disparar alertas si se detectaron anomalías
                anomalias = validacion.get('anomalias', [])
                if anomalias:
                    resumen['anomalias_detectadas'] += len(anomalias)
                    for anomalia in anomalias:
                        logger.warning(
                            f"Anomalía detectada en {estacion.nombre_estacion}: "
                            f"{anomalia.get('nombre_variable')} = {anomalia.get('valor')} {anomalia.get('unidad')} "
                            f"({anomalia.get('motivo')})"
                        )
                        # Forzar envío para que el correo llegue inmediatamente al ingeniero
                        alerta = AlertaService.procesar_anomalia(medicion, anomalia, forzar_envio=True)
                        if alerta:
                            resumen['alertas_enviadas'] += 1

                resumen['detalles'].append({
                    'estacion': estacion.nombre_estacion,
                    'valores': valores,
                    'estados': {
                        'nivel': validacion.get('estado_nivel'),
                        'temperatura': validacion.get('estado_temperatura'),
                        'precipitacion': validacion.get('estado_precipitacion'),
                        'humedad': validacion.get('estado_humedad'),
                    },
                    'anomalias_count': len(anomalias)
                })

            except Exception as e:
                logger.error(f"Error procesando estación {estacion.nombre_estacion}: {e}", exc_info=True)

        logger.info(
            f"Ciclo completado: {resumen['mediciones_creadas']} mediciones, "
            f"{resumen['anomalias_detectadas']} anomalías, "
            f"{resumen['alertas_enviadas']} alertas enviadas."
        )
        return resumen

    finally:
        _ciclo_lock.release()


def rellenar_historial_reciente(horas=336):
    """
    Rellena mediciones históricas continuas si el servidor estuvo apagado o
    si la base de datos no tiene suficientes registros en las últimas dos semanas (14 días).
    Garantiza que el tablero semanal comparativo y las gráficas históricas cuenten con
    series continuas completas de lunes a domingo.
    """
    ahora = timezone.localtime(timezone.now())
    estaciones = Estacion.objects.all()
    if not estaciones.exists():
        return

    paso_minutos = 10
    tiempo_inicio = ahora - timedelta(hours=horas)

    for estacion in estaciones:
        conteo_reciente = Medicion.objects.filter(
            id_estacion=estacion,
            fecha_hora__gte=tiempo_inicio
        ).count()

        # En 14 días a 10 min hay ~2016 intervalos; si ya hay al menos 1400 registros, omitir
        if conteo_reciente >= 1400:
            continue

        logger.info(f"Rellenando historial continuo de {horas}h para {estacion.nombre_estacion} ({conteo_reciente} existentes)...")

        # Cargar marcas de tiempo existentes en una sola consulta para máximo rendimiento
        existentes = set(
            Medicion.objects.filter(
                id_estacion=estacion,
                fecha_hora__gte=tiempo_inicio - timedelta(minutes=5),
                fecha_hora__lte=ahora + timedelta(minutes=5)
            ).values_list('fecha_hora', flat=True)
        )

        ultimo_m = Medicion.objects.filter(id_estacion=estacion).order_by('-fecha_hora').first()

        mediciones_a_crear = []
        t_cursor = tiempo_inicio
        minuto_alineado = (t_cursor.minute // 10) * 10
        t_cursor = t_cursor.replace(minute=minuto_alineado, second=0, microsecond=0)

        while t_cursor <= ahora:
            # Comprobar si existe medición en la ventana de +/- 4 minutos usando el set en memoria
            t_min = t_cursor - timedelta(minutes=4)
            t_max = t_cursor + timedelta(minutes=4)
            ya_esta = any(t_min <= dt <= t_max for dt in existentes)

            if not ya_esta:
                valores = _generar_valores_normales(estacion, t_cursor, ultimo_m)
                
                # Ocasional sospechoso para demostración de calidad (2% de probabilidad)
                if random.random() < 0.02:
                    valores = _aplicar_anomalia_controlada(estacion, valores)

                validacion = CalidadService.validar_medicion(estacion, valores, [ultimo_m] if ultimo_m else [])

                m_obj = Medicion(
                    id_estacion=estacion,
                    fecha_hora=t_cursor,
                    nivel_m=valores['nivel_m'],
                    caudal_m3s=valores['caudal_m3s'],
                    temperatura_c=valores['temperatura_c'],
                    precipitacion_mm=valores['precipitacion_mm'],
                    humedad_pct=valores['humedad_pct'],
                    estado_nivel=validacion.get('estado_nivel', 'Válido'),
                    estado_temperatura=validacion.get('estado_temperatura', 'Válido'),
                    estado_precipitacion=validacion.get('estado_precipitacion', 'Válido'),
                    estado_humedad=validacion.get('estado_humedad', 'Válido'),
                    origen='SIMULACION'
                )
                mediciones_a_crear.append(m_obj)
                ultimo_m = m_obj
                existentes.add(t_cursor)

            t_cursor += timedelta(minutes=paso_minutos)

        if mediciones_a_crear:
            Medicion.objects.bulk_create(mediciones_a_crear)
            logger.info(f"Historial generado con éxito: {len(mediciones_a_crear)} mediciones para {estacion.nombre_estacion}.")
