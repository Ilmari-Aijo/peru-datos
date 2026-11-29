"""Cliente de la API pública de datos de la Bolsa de Valores de Lima.

Son los mismos servicios que usa https://www.bvl.com.pe (host dataondemand.bvl.com.pe).
No están documentados oficialmente, así que pueden cambiar sin aviso.
"""
import datetime
import time

import requests

API = 'https://dataondemand.bvl.com.pe/v1'
DOCUMENTOS = 'https://documents.bvl.com.pe'

_cache = {}


def _pedir(metodo, ruta, ttl=60, **kwargs):
    clave = (metodo, ruta, repr(kwargs))
    guardado = _cache.get(clave)
    if guardado and time.time() - guardado[0] < ttl:
        return guardado[1]
    res = requests.request(metodo, API + ruta, timeout=30, **kwargs)
    res.raise_for_status()
    data = res.json()
    _cache[clave] = (time.time(), data)
    return data


def mercado(sector: str = ''):
    """Cotizaciones del día de todos los valores (o de un sector)."""
    return _pedir('POST', '/stock-quote/market',
                  json={'sector': sector, 'today': True, 'companyCode': '', 'inputCompany': ''})


def sectores():
    return _pedir('GET', '/sector', ttl=3600)


def indices():
    return _pedir('GET', '/indices')


def resumen_dia():
    return {
        'negociado': _pedir('GET', '/traded-amount/daily'),
        'tipo_cambio': _pedir('GET', '/exchange-rate'),
    }


def historico(nemonico: str, desde: str, hasta: str):
    return _pedir('GET', '/stock-quote/share-values/' + nemonico, ttl=600,
                  params={'startDate': desde, 'endDate': hasta})


def intradia(nemonico: str, fecha: str):
    return _pedir('GET', '/stock-quote/daily', params={'nemonico': nemonico, 'today': fecha})


def buscar_empresas(texto: str = '', sector: str = ''):
    return _pedir('POST', '/issuers/search', ttl=3600,
                  json={'firstLetter': '', 'sectorCode': sector, 'companyName': texto})


def empresa(codigo: str):
    return _pedir('GET', '/issuers/' + codigo, ttl=3600)


def hechos_importancia(rpj: str = '', desde: str = '', hasta: str = '', pagina: int = 1, tamano: int = 20):
    hoy = datetime.date.today()
    desde = desde or (hoy - datetime.timedelta(days=30)).isoformat()
    hasta = hasta or hoy.isoformat()
    cuerpo = {'search': '', 'startDate': desde, 'endDate': hasta, 'page': pagina, 'size': tamano}
    if rpj:
        cuerpo['rpjCode'] = rpj
    data = _pedir('POST', '/corporate-actions', ttl=300, json=cuerpo)
    for hecho in data.get('content', []):
        for doc in hecho.get('documents') or []:
            doc['url'] = DOCUMENTOS + doc.get('path', '')
    return data
