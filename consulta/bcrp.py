"""Cliente de la API pública de series estadísticas del BCRP.

Documentación: https://estadisticas.bcrp.gob.pe/estadisticas/series/ayuda/api
"""
import datetime
import time

import requests

API = 'https://estadisticas.bcrp.gob.pe/estadisticas/series/api/{codigos}/json/{inicio}/{fin}'

MESES = {'Ene': 1, 'Feb': 2, 'Mar': 3, 'Abr': 4, 'May': 5, 'Jun': 6,
         'Jul': 7, 'Ago': 8, 'Sep': 9, 'Set': 9, 'Oct': 10, 'Nov': 11, 'Dic': 12}

# Indicadores disponibles: codigo -> (nombre, unidad, frecuencia 'D' diaria / 'M' mensual)
INDICADORES = {
    'PD04722MM': ('Tasa de referencia BCRP', '%', 'M'),
    'PN01273PM': ('Inflación anual (Lima, 12 meses)', '%', 'M'),
    'PN01271PM': ('Inflación mensual (Lima)', '%', 'M'),
    'PN01207PM': ('Dólar interbancario (promedio mensual)', 'S/', 'M'),
    'PD04704XD': ('Oro (Londres)', 'US$/oz', 'D'),
    'PN01652XM': ('Cobre (LME)', 'ctv US$/lb', 'M'),
    'PD31893DD': ('Bono soberano 10 años', '%', 'D'),
    'PN00027MM': ('Reservas internacionales netas', 'mill. US$', 'M'),
}

USD_COMPRA, USD_VENTA = 'PD04639PD', 'PD04640PD'
EUR_COMPRA, EUR_VENTA = 'PD04647PD', 'PD04648PD'

_cache = {}
_TTL = 600  # segundos


def _parse_periodo(nombre: str) -> str:
    """'01.Oct.26' -> '2026-10-01' ; 'Oct.2026' -> '2026-10'."""
    partes = nombre.split('.')
    if len(partes) == 3:
        dia, mes, anio = partes
        return '20{}-{:02d}-{:02d}'.format(anio, MESES[mes], int(dia))
    mes, anio = partes
    return '{}-{:02d}'.format(anio, MESES[mes])


def _num(valor):
    try:
        return float(valor)
    except (TypeError, ValueError):
        return None  # 'n.d.' = no disponible (feriados, fines de semana)


def get_series(codigos, inicio: str, fin: str):
    """Devuelve [{'fecha': ..., 'valores': [..]}] solo con filas que tengan algún dato."""
    clave = (tuple(codigos), inicio, fin)
    guardado = _cache.get(clave)
    if guardado and time.time() - guardado[0] < _TTL:
        return guardado[1]
    url = API.format(codigos='-'.join(codigos), inicio=inicio, fin=fin)
    res = requests.get(url, timeout=30)
    res.raise_for_status()
    try:
        periodos = res.json().get('periods', [])
    except ValueError:
        periodos = []  # el BCRP responde HTML vacío cuando no hay datos en el rango
    filas = []
    for p in periodos:
        valores = [_num(v) for v in p['values']]
        if any(v is not None for v in valores):
            filas.append({'fecha': _parse_periodo(p['name']), 'valores': valores})
    _cache[clave] = (time.time(), filas)
    return filas


def rango_por_defecto(frecuencia: str):
    hoy = datetime.date.today()
    if frecuencia == 'D':
        return (hoy - datetime.timedelta(days=365)).isoformat(), hoy.isoformat()
    return '{}-{}'.format(hoy.year - 3, hoy.month), '{}-{}'.format(hoy.year, hoy.month)


def normalizar_rango(frecuencia: str, desde: str, hasta: str):
    """Acepta fechas 'AAAA-MM-DD' y las adapta a la frecuencia de la serie."""
    defecto = rango_por_defecto(frecuencia)
    desde, hasta = desde or defecto[0], hasta or defecto[1]
    if frecuencia == 'M':
        desde, hasta = desde[:7], hasta[:7]
    return desde, hasta


def get_tipo_cambio(desde: str = '', hasta: str = ''):
    desde, hasta = normalizar_rango('D', desde, hasta)
    filas = get_series([USD_COMPRA, USD_VENTA, EUR_COMPRA, EUR_VENTA], desde, hasta)
    return [{
        'fecha': f['fecha'],
        'usd_compra': f['valores'][0], 'usd_venta': f['valores'][1],
        'eur_compra': f['valores'][2], 'eur_venta': f['valores'][3],
    } for f in filas]


def get_indicador(codigo: str, desde: str = '', hasta: str = ''):
    nombre, unidad, frecuencia = INDICADORES[codigo]
    desde, hasta = normalizar_rango(frecuencia, desde, hasta)
    filas = get_series([codigo], desde, hasta)
    return {
        'codigo': codigo, 'nombre': nombre, 'unidad': unidad, 'frecuencia': frecuencia,
        'datos': [{'fecha': f['fecha'], 'valor': f['valores'][0]} for f in filas],
    }


def get_resumen_indicadores():
    resumen = []
    for codigo, (nombre, unidad, frecuencia) in INDICADORES.items():
        item = {'codigo': codigo, 'nombre': nombre, 'unidad': unidad, 'frecuencia': frecuencia,
                'valor': None, 'fecha': None, 'anterior': None}
        try:
            datos = get_indicador(codigo)['datos']
            if datos:
                item['valor'], item['fecha'] = datos[-1]['valor'], datos[-1]['fecha']
                if len(datos) > 1:
                    item['anterior'] = datos[-2]['valor']
        except requests.RequestException:
            pass
        resumen.append(item)
    return resumen
