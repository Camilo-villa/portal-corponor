import json
from pathlib import Path
from datetime import timedelta
from django.shortcuts import render, get_object_or_404
from django.http import JsonResponse, Http404
from django.utils import timezone
from django.conf import settings
from .models import Estacion
from apps.mediciones.models import Medicion
from apps.alertas.models import Alerta
from apps.mediciones.views import obtener_datos_tablero_semanal, VARIABLES_CATALOGO

def dashboard_view(request):
    """
    Vista principal: Mapa interactivo de la cuenca del Río Pamplonita y Dashboard general (Mockup 1).
    """
    estaciones = Estacion.objects.all().order_by('nombre_estacion')
    ahora = timezone.now()

    # Contar estaciones disponibles (con datos al día)
    estaciones_con_estado = []
    total_disponibles = 0
    ultimo_dato_global = None

    for est in estaciones:
        estado_info = est.get_estado_actualizacion()
        if estado_info['al_dia']:
            total_disponibles += 1
        
        if estado_info['ultimo_dato']:
            f_loc = timezone.localtime(estado_info['ultimo_dato']) if timezone.is_aware(estado_info['ultimo_dato']) else estado_info['ultimo_dato']
            if not ultimo_dato_global or f_loc > ultimo_dato_global:
                ultimo_dato_global = f_loc

        estaciones_con_estado.append({
            'obj': est,
            'estado': estado_info,
            'ultima_medicion': est.get_ultima_medicion()
        })

    # Contar anomalías / alertas de las últimas 24 horas
    hace_24h = ahora - timedelta(hours=24)
    total_anomalias = Alerta.objects.filter(fecha_hora__gte=hace_24h).count()

    context = {
        'estaciones_con_estado': estaciones_con_estado,
        'estaciones': estaciones,
        'total_estaciones': estaciones.count(),
        'estaciones_disponibles': total_disponibles,
        'total_anomalias': total_anomalias,
        'ultimo_dato_global': ultimo_dato_global,
        'hora_actual': ahora,
        'frecuencia_prevista': '10 Min',
        'pagina_activa': 'inicio'
    }
    return render(request, 'dashboard.html', context)


def detalle_estacion_view(request, estacion_id):
    """
    Panel de información de una estación específica (Requisito 7).
    Muestra:
    - Nombre, municipio, tipo, última actualización
    - Tarjetas individuales para Nivel, Caudal, Temperatura, Precipitación, Humedad
    - Estados visuales: Verde (Válido), Rojo (Sospechoso), Vacío (Faltante)
    """
    estacion = get_object_or_404(Estacion, id_estacion=estacion_id)
    todas_estaciones = Estacion.objects.all().order_by('nombre_estacion')
    
    ultima_medicion = estacion.get_ultima_medicion()
    estado_actualizacion = estacion.get_estado_actualizacion()

    # Registros de hoy desde las 12:01 a. m. local UTC-5 (Requisito 8)
    ahora_colombia = timezone.localtime(timezone.now())
    inicio_dia = ahora_colombia.replace(hour=0, minute=1, second=0, microsecond=0)

    registros_hoy = estacion.mediciones.filter(
        fecha_hora__gte=inicio_dia
    ).order_by('-fecha_hora')

    context = {
        'estacion': estacion,
        'todas_estaciones': todas_estaciones,
        'ultima_medicion': ultima_medicion,
        'estado_actualizacion': estado_actualizacion,
        'registros_hoy': registros_hoy,
        'total_registros_hoy': registros_hoy.count(),
        'pagina_activa': 'tiempo_real'
    }
    return render(request, 'estaciones/detalle.html', context)


def api_estaciones_geojson(request):
    """API GeoJSON que retorna los marcadores geográficos de las estaciones."""
    estaciones = Estacion.objects.all()
    features = []

    for est in estaciones:
        if est.latitud and est.longitud:
            estado = est.get_estado_actualizacion()
            ultima = est.get_ultima_medicion()
            
            props = {
                'id_estacion': est.id_estacion,
                'nombre_estacion': est.nombre_estacion,
                'tipo_estacion': est.tipo_estacion or 'Hidrometeorológica',
                'municipio': est.municipio or 'Sin municipio',
                'fecha_en_linea': est.fecha_en_linea.strftime('%d/%m/%Y') if est.fecha_en_linea else 'No disponible',
                'latitud': est.latitud,
                'longitud': est.longitud,
                'estado_al_dia': estado['al_dia'],
                'estado_texto': estado['estado'],
                'estado_mensaje': estado['mensaje'],
                'color': estado['color'],
                'ultimo_dato': timezone.localtime(estado['ultimo_dato']).strftime('%d/%m/%Y %I:%M %p') if estado['ultimo_dato'] else 'Sin datos',
                'url_detalle': f"/estaciones/{est.id_estacion}/"
            }
            if ultima:
                props.update({
                    'nivel_m': ultima.nivel_m,
                    'temperatura_c': ultima.temperatura_c,
                    'precipitacion_mm': ultima.precipitacion_mm,
                    'humedad_pct': ultima.humedad_pct,
                    'caudal_ls': ultima.caudal_ls
                })

            features.append({
                'type': 'Feature',
                'geometry': {
                    'type': 'Point',
                    'coordinates': [est.longitud, est.latitud]
                },
                'properties': props
            })

    return JsonResponse({'type': 'FeatureCollection', 'features': features})


def api_capa_geojson(request, capa_nombre):
    """Sirve las capas vectoriales geográficas del mapa."""
    capas_validas = {
        'rios': 'rio_pamplonita.geojson',
        'cuenca': 'cuenca_pamplonita.geojson',
        'municipios': 'municipios.geojson',
        'limite': 'limite_departamento.geojson'
    }
    if capa_nombre not in capas_validas:
        raise Http404("Capa geográfica no encontrada")

    archivo = settings.BASE_DIR / 'static' / 'geojson' / capas_validas[capa_nombre]
    if not archivo.exists():
        raise Http404("Archivo de capa no disponible")

    with open(archivo, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return JsonResponse(data)
