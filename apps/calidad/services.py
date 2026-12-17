"""
Servicio de Validación de Calidad de Datos Hidrometeorológicos CORPONOR.
Implementa:
1. Filtro Grueso (regional)
2. Filtro Fino (por estación)
3. Validación de Saltos Bruscos (temperatura, con los últimos 5 registros válidos)
4. Conservación íntegra de registros originales con etiquetado de calidad y motivo.
"""

import logging
from .models import Umbral

logger = logging.getLogger(__name__)

# Umbrales generales regionales (Filtro Grueso) por defecto
UMBRALES_GRUESOS_DEFAULT = {
    'nivel_m': {'min': 0.0, 'max': 10.0, 'unidad': 'm', 'nombre': 'Nivel'},
    'caudal_m3s': {'min': 0.0, 'max': 50.0, 'unidad': 'm³/s', 'nombre': 'Caudal'},
    'temperatura_c': {'min': 0.0, 'max': 50.0, 'unidad': '°C', 'nombre': 'Temperatura'},
    'precipitacion_mm': {'min': 0.0, 'max': 80.0, 'unidad': 'mm', 'nombre': 'Precipitación'},
    'humedad_pct': {'min': 10.0, 'max': 100.0, 'unidad': '%', 'nombre': 'Humedad relativa'},
}

# Límite máximo de variación para salto brusco en temperatura (°C)
DELTA_MAX_SALTO_TEMPERATURA = 4.0

class CalidadService:
    @staticmethod
    def validar_medicion(estacion, valores_dict, registros_previos=None):
        """
        Valida un conjunto de mediciones recibidas para una estación.
        
        Args:
            estacion: Instancia de Estacion
            valores_dict: Diccionario con claves:
                - nivel_m
                - caudal_m3s
                - temperatura_c
                - precipitacion_mm
                - humedad_pct
            registros_previos: Queryset o lista de las últimas mediciones válidas para la estación
            
        Returns:
            dict con estados por variable y lista de anomalías/motivos detectados.
            Ejemplo:
            {
                'estado_nivel': 'Válido',
                'estado_temperatura': 'Sospechoso',
                'estado_precipitacion': 'Válido',
                'estado_humedad': 'Válido',
                'anomalias': [
                    {
                        'variable': 'temperatura_c',
                        'nombre_variable': 'Temperatura',
                        'valor': 35.8,
                        'unidad': '°C',
                        'motivo': 'Filtro fino: supera umbral máximo (32.0 °C)'
                    }
                ]
            }
        """
        estados = {
            'estado_nivel': 'Válido',
            'estado_temperatura': 'Válido',
            'estado_precipitacion': 'Válido',
            'estado_humedad': 'Válido',
            'anomalias': []
        }

        # Obtener umbrales de la BD para esta estación
        umbrales_bd = Umbral.objects.filter(id_estacion=estacion)
        umbrales_map = {}
        for u in umbrales_bd:
            key = (u.variable.lower().strip(), (u.tipo_filtro or 'fino').lower().strip())
            umbrales_map[key] = u

        # Mapeo de variables
        vars_info = [
            ('nivel_m', 'estado_nivel', 'Nivel', 'm'),
            ('temperatura_c', 'estado_temperatura', 'Temperatura', '°C'),
            ('precipitacion_mm', 'estado_precipitacion', 'Precipitación', 'mm'),
            ('humedad_pct', 'estado_humedad', 'Humedad relativa', '%'),
        ]

        for var_key, estado_key, var_nombre, var_unidad in vars_info:
            valor = valores_dict.get(var_key)
            if valor is None:
                estados[estado_key] = 'Faltante'
                continue

            try:
                valor_float = float(valor)
            except (ValueError, TypeError):
                estados[estado_key] = 'Sospechoso'
                estados['anomalias'].append({
                    'variable': var_key,
                    'nombre_variable': var_nombre,
                    'valor': valor,
                    'unidad': var_unidad,
                    'motivo': f'Formato no numérico inválido: {valor}'
                })
                continue

            # 1. FILTRO GRUESO (Regional: Violación de límites físicos = INVÁLIDO)
            umbral_grueso = umbrales_map.get((var_key, 'grueso'))
            min_grueso = umbral_grueso.valor_minimo if umbral_grueso and umbral_grueso.valor_minimo is not None else UMBRALES_GRUESOS_DEFAULT[var_key]['min']
            max_grueso = umbral_grueso.valor_maximo if umbral_grueso and umbral_grueso.valor_maximo is not None else UMBRALES_GRUESOS_DEFAULT[var_key]['max']

            if valor_float < min_grueso or valor_float > max_grueso:
                estados[estado_key] = 'Inválido'
                motivo = f"Filtro grueso: valor {valor_float} {var_unidad} fuera de rango regional [{min_grueso} - {max_grueso}]"
                estados['anomalias'].append({
                    'variable': var_key,
                    'nombre_variable': var_nombre,
                    'valor': valor_float,
                    'unidad': var_unidad,
                    'motivo': motivo,
                    'estado_calidad': 'Inválido',
                    'umbral_min': min_grueso,
                    'umbral_max': max_grueso
                })
                continue # Violación física gruesa, se cataloga directamente como Inválido

            # 2. FILTRO FINO (Por estación: Fuera de rango local = SOSPECHOSO)
            umbral_fino = umbrales_map.get((var_key, 'fino'))
            if umbral_fino:
                min_fino = umbral_fino.valor_minimo
                max_fino = umbral_fino.valor_maximo
                es_sospechoso_fino = False
                motivo_fino = ""

                if min_fino is not None and valor_float < min_fino:
                    es_sospechoso_fino = True
                    motivo_fino = f"Filtro fino: valor {valor_float} {var_unidad} inferior al mínimo para {estacion.nombre_estacion} ({min_fino} {var_unidad})"
                elif max_fino is not None and valor_float > max_fino:
                    es_sospechoso_fino = True
                    motivo_fino = f"Filtro fino: valor {valor_float} {var_unidad} superior al máximo para {estacion.nombre_estacion} ({max_fino} {var_unidad})"

                if es_sospechoso_fino:
                    estados[estado_key] = 'Sospechoso'
                    estados['anomalias'].append({
                        'variable': var_key,
                        'nombre_variable': var_nombre,
                        'valor': valor_float,
                        'unidad': var_unidad,
                        'motivo': motivo_fino,
                        'estado_calidad': 'Sospechoso',
                        'umbral_min': min_fino,
                        'umbral_max': max_fino
                    })
                    continue
            else:
                # Si una variable no tiene umbrales finos configurados, se aplica filtro grueso y se deja aviso administrativo
                logger.info(f"Aviso administrativo: La estación {estacion.nombre_estacion} no tiene umbral fino para {var_nombre}. Se aplicó filtro grueso.")

            # 3. VALIDACIÓN DE SALTOS BRUSCOS (Solo para temperatura)
            # REGLA OBLIGATORIA: NO aplicar a precipitación.
            # Requiere exactamente al menos 5 registros previos válidos disponibles.
            if var_key == 'temperatura_c':
                umbral_salto = umbral_fino or umbrales_map.get(('temperatura_c', 'salto'))
                aplica_salto = True
                if umbral_salto and hasattr(umbral_salto, 'aplica_salto_brusco'):
                    aplica_salto = umbral_salto.aplica_salto_brusco

                if aplica_salto and registros_previos is not None:
                    # Filtrar los últimos 5 registros anteriores válidos
                    previos_temp_validos = []
                    for reg in registros_previos:
                        # Debe ser un registro anterior válido en temperatura
                        if getattr(reg, 'estado_temperatura', '') == 'Válido' and getattr(reg, 'temperatura_c', None) is not None:
                            previos_temp_validos.append(reg.temperatura_c)
                        if len(previos_temp_validos) == 5:
                            break

                    # Solo evaluar si se dispone de al menos 5 registros previos válidos
                    if len(previos_temp_validos) == 5:
                        ultimo_valido = previos_temp_validos[0]
                        promedio_5_previos = sum(previos_temp_validos) / 5.0
                        diferencia_inmediata = abs(valor_float - ultimo_valido)
                        diferencia_promedio = abs(valor_float - promedio_5_previos)

                        if diferencia_inmediata > DELTA_MAX_SALTO_TEMPERATURA or diferencia_promedio > DELTA_MAX_SALTO_TEMPERATURA:
                            estados[estado_key] = 'Sospechoso'
                            motivo_salto = (
                                f"Salto brusco de temperatura: variación de {diferencia_inmediata:.1f} °C "
                                f"frente a registros previos (límite permitido: {DELTA_MAX_SALTO_TEMPERATURA} °C)"
                            )
                            estados['anomalias'].append({
                                'variable': var_key,
                                'nombre_variable': var_nombre,
                                'valor': valor_float,
                                'unidad': var_unidad,
                                'motivo': motivo_salto,
                                'estado_calidad': 'Sospechoso',
                                'umbral_min': None,
                                'umbral_max': None
                            })

        return estados
