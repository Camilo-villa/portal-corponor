import csv
from datetime import datetime, date, timedelta
from django.shortcuts import render, get_object_or_404
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from apps.estaciones.models import Estacion
from apps.mediciones.models import Medicion
from apps.alertas.models import Alerta
from .models import RegistroDescarga

# Variables catálogo oficial
VARIABLES_METADATA = {
    'todas': {'nombre': 'Todas las variables', 'unidad': '-'},
    'nivel_m': {'nombre': 'Nivel del agua', 'unidad': 'm'},
    'caudal_ls': {'nombre': 'Caudal', 'unidad': 'l/s'},
    'temperatura_c': {'nombre': 'Temperatura', 'unidad': '°C'},
    'precipitacion_mm': {'nombre': 'Precipitación', 'unidad': 'mm (10 min)'},
    'humedad_pct': {'nombre': 'Humedad relativa', 'unidad': '%'},
}

def centro_descargas_view(request):
    """Renderiza la vista principal del Centro de Descargas (según mockup)."""
    estaciones = Estacion.objects.all()
    hoy = timezone.now().date()
    hace_7_dias = hoy - timedelta(days=7)
    estacion_param = request.GET.get('estacion', 'todas')

    context = {
        'estaciones': estaciones,
        'estacion_seleccionada_id': estacion_param,
        'fecha_inicial_default': hace_7_dias.strftime('%Y-%m-%d'),
        'fecha_final_default': hoy.strftime('%Y-%m-%d'),
        'total_descargas': RegistroDescarga.objects.count(),
        'pagina_activa': 'descargas'
    }
    return render(request, 'descargas/index.html', context)


@csrf_exempt
def exportar_csv_view(request):
    """
    Genera y descarga el archivo CSV con los datos solicitados.
    Registra al usuario y la descarga en la tabla registro_descarga.
    Compatible al 100% con Excel (UTF-8 con BOM 'utf-8-sig').
    """
    estacion_id = request.GET.get('estacion') or request.POST.get('estacion')
    variable = request.GET.get('variable', 'todas') or request.POST.get('variable', 'todas')
    fecha_inicio_str = request.GET.get('fecha_inicio') or request.POST.get('fecha_inicio')
    fecha_fin_str = request.GET.get('fecha_fin') or request.POST.get('fecha_fin')
    
    nombre_usuario = (request.POST.get('nombre_usuario') or request.GET.get('nombre_usuario') or '').strip()
    correo_usuario = (request.POST.get('correo_usuario') or request.GET.get('correo_usuario') or '').strip()

    # Validación estricta: Toda descarga exige obligatoriamente Nombre y Correo
    if not nombre_usuario or not correo_usuario or '@' not in correo_usuario:
        return HttpResponse(
            "Acceso restringido: Es obligatorio ingresar su Nombre y Correo electrónico en el Centro de Descargas para exportar datos hidrometeorológicos.",
            status=400,
            content_type="text/plain; charset=utf-8"
        )

    hoy = timezone.now().date()
    try:
        fecha_inicio = datetime.strptime(fecha_inicio_str, '%Y-%m-%d').date() if fecha_inicio_str else hoy - timedelta(days=7)
    except ValueError:
        fecha_inicio = hoy - timedelta(days=7)

    try:
        fecha_fin = datetime.strptime(fecha_fin_str, '%Y-%m-%d').date() if fecha_fin_str else hoy
    except ValueError:
        fecha_fin = hoy

    # Filtro base
    qs = Medicion.objects.select_related('id_estacion').filter(
        fecha_hora__date__gte=fecha_inicio,
        fecha_hora__date__lte=fecha_fin
    )

    origen_param = request.GET.get('origen') or request.POST.get('origen')
    if origen_param == 'real':
        qs = qs.filter(origen='REAL')
    elif origen_param == 'simulacion':
        qs = qs.filter(origen='SIMULACION')

    estacion_obj = None
    if estacion_id and estacion_id != 'todas':
        qs = qs.filter(id_estacion_id=estacion_id)
        estacion_obj = Estacion.objects.filter(id_estacion=estacion_id).first()

    qs = qs.order_by('-fecha_hora')

    # Guardar en registro_descarga
    try:
        RegistroDescarga.objects.create(
            nombre_usuario=nombre_usuario or 'Usuario Público',
            correo_usuario=correo_usuario or 'anonimo@portal.corponor',
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_fin
        )
    except Exception as e:
        pass

    # Mapa de alertas recientes para añadir motivo de sospecha cuando corresponda
    alertas_dict = {}
    medicion_ids = list(qs.values_list('id_medicion', flat=True)[:2000])
    if medicion_ids:
        alertas_qs = Alerta.objects.filter(id_medicion_id__in=medicion_ids)
        for a in alertas_qs:
            alertas_dict[(a.id_medicion_id, a.variable.lower())] = a.motivo

    # Preparar respuesta HTTP CSV con codificación utf-8-sig (BOM para Excel)
    nombre_archivo = f"CORPONOR_datos_{estacion_obj.nombre_estacion.replace(' ', '_') if estacion_obj else 'todas'}_{fecha_inicio}_{fecha_fin}.csv"
    response = HttpResponse(content_type='text/csv; charset=utf-8-sig')
    response['Content-Disposition'] = f'attachment; filename="{nombre_archivo}"'

    writer = csv.writer(response, delimiter=',', quoting=csv.QUOTE_MINIMAL)

    # Encabezados obligatorios según requerimiento 13:
    # Estación, Variable, Valor, Unidad, Fecha, Hora, Estado de calidad, Motivo de sospecha, Origen
    writer.writerow([
        'Estacion',
        'Municipio',
        'Fecha (UTC-5)',
        'Hora (UTC-5)',
        'Variable',
        'Valor',
        'Unidad',
        'Estado de Calidad',
        'Motivo de Sospecha',
        'Origen'
    ])

    for m in qs:
        fecha_str = m.fecha_hora.strftime('%d/%m/%Y')
        hora_str = m.fecha_hora.strftime('%H:%M:%S')
        nombre_est = m.id_estacion.nombre_estacion
        municipio = m.id_estacion.municipio or ''

        # Filas por variable
        vars_a_exportar = []
        if variable in ['todas', 'nivel_m']:
            vars_a_exportar.append(('Nivel', m.nivel_m, 'm', m.estado_nivel, 'nivel_m'))
        if variable in ['todas', 'caudal_ls']:
            vars_a_exportar.append(('Caudal', m.caudal_ls, 'l/s', m.estado_nivel, 'caudal_m3s'))
        if variable in ['todas', 'temperatura_c']:
            vars_a_exportar.append(('Temperatura', m.temperatura_c, '°C', m.estado_temperatura, 'temperatura_c'))
        if variable in ['todas', 'precipitacion_mm']:
            vars_a_exportar.append(('Precipitación (10 min)', m.precipitacion_mm, 'mm', m.estado_precipitacion, 'precipitacion_mm'))
        if variable in ['todas', 'humedad_pct']:
            vars_a_exportar.append(('Humedad relativa', m.humedad_pct, '%', m.estado_humedad, 'humedad_pct'))

        for var_nombre, valor, unidad, estado, var_key in vars_a_exportar:
            motivo = ''
            if estado in ['Sospechoso', 'Inválido']:
                motivo = alertas_dict.get((m.id_medicion, var_key), 'Dato fuera de umbral de calidad')
            
            valor_formateado = '' if valor is None else f"{valor}"
            origen_str = 'SIMULACION' if getattr(m, 'es_simulado', False) else 'REAL'
            
            writer.writerow([
                nombre_est,
                municipio,
                fecha_str,
                hora_str,
                var_nombre,
                valor_formateado,
                unidad,
                estado,
                motivo,
                origen_str
            ])

    return response
