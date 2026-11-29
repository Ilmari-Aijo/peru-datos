"""Estadísticas oficiales del Sistema Privado de Pensiones publicadas por la SBS.

La SBS publica sus boletines en Excel en intranet2.sbs.gob.pe:
  /estadistica/financiera/{año}/{Mes}/{CÓDIGO}-{mm}{año}.XLS

  FP-1232  Comisiones, prima de seguro y aporte obligatorio (mensual)
  FP-1359  Valor cuota diario de los fondos 0 a 3 (un archivo por mes)

Los archivos de meses cerrados no cambian, así que se guardan en data/sbs/.
"""
import datetime
import os
import threading
import time

import requests
import xlrd

BASE = 'https://intranet2.sbs.gob.pe/estadistica/financiera'
MESES = [('Enero', 'en'), ('Febrero', 'fe'), ('Marzo', 'ma'), ('Abril', 'ab'), ('Mayo', 'my'), ('Junio', 'jn'),
         ('Julio', 'jl'), ('Agosto', 'ag'), ('Setiembre', 'se'), ('Octubre', 'oc'), ('Noviembre', 'no'), ('Diciembre', 'di')]
AFPS = ('Habitat', 'Integra', 'Prima', 'Profuturo')
CACHE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'sbs')

_lock = threading.Lock()
_ultima_peticion = [0.0]
_memoria = {}  # archivos del mes en curso o "no publicado aún": (momento, contenido)
_TTL_RECIENTE = 6 * 3600


def _url(codigo, anio, mes):
    nombre, abrev = MESES[mes - 1]
    return '{}/{}/{}/{}-{}{}.XLS'.format(BASE, anio, nombre, codigo, abrev, anio)


def _archivo(codigo, anio, mes):
    """Contenido del Excel o None si la SBS aún no lo publicó."""
    hoy = datetime.date.today()
    cerrado = (anio, mes) < (hoy.year, hoy.month) and (hoy - datetime.date(anio, mes, 1)).days > 45
    ruta = os.path.join(CACHE, '{}-{}-{:02d}.xls'.format(codigo, anio, mes))
    if cerrado and os.path.exists(ruta):
        with open(ruta, 'rb') as f:
            return f.read()
    clave = (codigo, anio, mes)
    guardado = _memoria.get(clave)
    if guardado and time.time() - guardado[0] < _TTL_RECIENTE:
        return guardado[1]
    with _lock:  # como máximo una petición por segundo a la SBS
        espera = 1 - (time.time() - _ultima_peticion[0])
        if espera > 0:
            time.sleep(espera)
        res = requests.get(_url(codigo, anio, mes), timeout=60)
        _ultima_peticion[0] = time.time()
    if res.status_code == 404:
        contenido = None
    else:
        res.raise_for_status()
        contenido = res.content
        if not contenido.startswith(b'\xd0\xcf\x11\xe0'):  # firma de un .xls; otra cosa sería una página de bloqueo
            raise RuntimeError('La SBS no devolvió un Excel válido.')
    if contenido and cerrado:
        os.makedirs(CACHE, exist_ok=True)
        with open(ruta, 'wb') as f:
            f.write(contenido)
    else:
        _memoria[clave] = (time.time(), contenido)
    return contenido


def _mes_anterior(anio, mes):
    return (anio - 1, 12) if mes == 1 else (anio, mes - 1)


def _ultimo_disponible(codigo, anio=None, mes=None, intentos=4):
    if anio is None:
        hoy = datetime.date.today()
        anio, mes = hoy.year, hoy.month
    for _ in range(intentos):
        contenido = _archivo(codigo, anio, mes)
        if contenido:
            return anio, mes, contenido
        anio, mes = _mes_anterior(anio, mes)
    return None


def _num(valor):
    try:
        return round(float(valor), 6)
    except (TypeError, ValueError):
        return None


# ---------------- Comisiones (FP-1232) ----------------

def comisiones(anio=None, mes=None):
    encontrado = _ultimo_disponible('FP-1232', anio, mes, intentos=4 if anio is None else 1)
    if not encontrado:
        return None
    anio, mes, contenido = encontrado
    hoja = xlrd.open_workbook(file_contents=contenido).sheet_by_index(0)
    bloques, actual = {}, None
    rma = None
    for r in range(hoja.nrows):
        fila = [c for c in hoja.row_values(r)]
        primera = str(fila[0]).strip()
        texto = ' '.join(str(c) for c in fila)
        if 'Esquema de Comisi' in texto:
            actual = 'saldo' if 'Saldo' in texto else 'flujo'
            bloques[actual] = []
        elif 'Máxima Asegurable' in texto and rma is None:
            cifra = texto.split('S/')[-1].strip().rstrip('.').replace('.', '').replace(',', '.')
            rma = _num(cifra)
        elif actual and (primera in AFPS or primera.startswith('Promedio')):
            bloques[actual].append({
                'afp': primera.rstrip(' 0123456789/'),
                'comision': _num(fila[1]), 'prima_seguro': _num(fila[2]),
                'aporte_obligatorio': _num(fila[3]), 'descuento_total': _num(fila[4]),
            })
    return {
        'periodo': '{}-{:02d}'.format(anio, mes),
        'comision_sobre_saldo': bloques.get('saldo', []),
        'comision_sobre_flujo': bloques.get('flujo', []),
        'remuneracion_maxima_asegurable': rma,
        'fuente': _url('FP-1232', anio, mes),
    }


# ---------------- Valor cuota (FP-1359) ----------------

def _valor_cuota_mes(contenido, fondo):
    libro = xlrd.open_workbook(file_contents=contenido)
    hoja = libro.sheet_by_index(fondo)
    filas, cabecera = [], None
    for r in range(hoja.nrows):
        celdas = hoja.row(r)
        if cabecera is None:
            if str(celdas[0].value).strip().startswith('D'):  # "Día"
                cabecera = [str(c.value).split()[0] if str(c.value).strip() else '' for c in celdas]
            continue
        if celdas[0].ctype != xlrd.XL_CELL_DATE:
            continue
        fecha = xlrd.xldate_as_datetime(celdas[0].value, libro.datemode).date().isoformat()
        fila = {'fecha': fecha}
        for i, afp in enumerate(cabecera[1:], start=1):
            if afp in AFPS:
                fila[afp] = _num(celdas[i].value)
        filas.append(fila)
    return filas


def valor_cuota(fondo: int = 2, meses: int = 12):
    """Serie diaria del valor cuota del fondo indicado durante los últimos `meses` publicados."""
    if fondo not in (0, 1, 2, 3):
        raise ValueError('El fondo debe ser 0, 1, 2 o 3.')
    meses = max(1, min(meses, 60))
    ultimo = _ultimo_disponible('FP-1359')
    if not ultimo:
        return {'fondo': fondo, 'datos': []}
    anio, mes, contenido = ultimo
    datos = _valor_cuota_mes(contenido, fondo)
    for _ in range(meses - 1):
        anio, mes = _mes_anterior(anio, mes)
        previo = _archivo('FP-1359', anio, mes)
        if not previo:
            break
        datos = _valor_cuota_mes(previo, fondo) + datos
    return {'fondo': fondo, 'afps': list(AFPS), 'datos': datos}
