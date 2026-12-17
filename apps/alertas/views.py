from django.shortcuts import render
from django.http import JsonResponse
from .models import Alerta

def lista_alertas_api(request):
    """Retorna las últimas alertas registradas en formato JSON."""
    alertas = Alerta.objects.select_related('id_medicion__id_estacion').order_by('-fecha_hora')[:50]
    data = []
    for a in alertas:
        data.append({
            'id': a.id_alerta,
            'estacion': a.id_medicion.id_estacion.nombre_estacion,
            'variable': a.variable,
            'motivo': a.motivo,
            'fecha_hora': a.fecha_hora.strftime('%d/%m/%Y %H:%M'),
        })
    return JsonResponse({'status': 'ok', 'alertas': data})
