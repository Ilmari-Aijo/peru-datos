"""Padrón reducido del RUC publicado por SUNAT (fuente oficial, actualización diaria).

https://www2.sunat.gob.pe/padron_reducido_ruc.zip  (~400 MB comprimido, ~1.6 GB de texto)

Se descarga una vez, se importa a una base SQLite local y las consultas se
resuelven sin conexión. Para actualizar, se vuelve a descargar.
"""
import io
import os
import sqlite3
import threading
import time
import zipfile

import requests

URL = 'https://www2.sunat.gob.pe/padron_reducido_ruc.zip'
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARPETA = os.path.join(RAIZ, 'data')
ZIP = os.path.join(CARPETA, 'padron_reducido_ruc.zip')
DB = os.path.join(CARPETA, 'padron.db')

COLUMNAS = ['ruc', 'nombre', 'estado', 'condicion', 'ubigeo', 'tipo_via', 'nombre_via', 'codigo_zona',
            'tipo_zona', 'numero', 'interior', 'lote', 'departamento', 'manzana', 'kilometro']

_estado = {'fase': 'inactivo', 'progreso': 0.0, 'mensaje': '', 'error': None}
_lock = threading.Lock()


def _set(**kw):
    with _lock:
        _estado.update(kw)


def estado():
    info = dict(_estado)
    info['instalado'] = os.path.exists(DB)
    if info['instalado']:
        try:
            con = sqlite3.connect('file:{}?mode=ro'.format(DB), uri=True)
            meta = dict(con.execute('SELECT clave, valor FROM meta').fetchall())
            con.close()
            info.update(registros=int(meta.get('registros', 0)), actualizado=meta.get('actualizado'),
                        fecha_sunat=meta.get('fecha_sunat'))
        except sqlite3.Error:
            info['instalado'] = False
    return info


def tamano_remoto():
    r = requests.head(URL, timeout=30, allow_redirects=True)
    return int(r.headers.get('content-length', 0)), r.headers.get('last-modified')


# ---------------- Descarga e importación ----------------

def _descargar():
    os.makedirs(CARPETA, exist_ok=True)
    parcial = ZIP + '.part'
    with requests.get(URL, stream=True, timeout=60) as r:
        r.raise_for_status()
        total = int(r.headers.get('content-length', 0)) or 1
        fecha = r.headers.get('last-modified', '')
        hecho = 0
        with open(parcial, 'wb') as f:
            for trozo in r.iter_content(1 << 20):
                f.write(trozo)
                hecho += len(trozo)
                _set(progreso=hecho / total, mensaje='Descargando {:.0f} de {:.0f} MB'.format(hecho / 1e6, total / 1e6))
    os.replace(parcial, ZIP)
    return fecha


def importar_zip(ruta_zip, ruta_db, fecha_sunat=''):
    """Importa el TXT del zip a SQLite. Devuelve el número de registros."""
    temporal = ruta_db + '.nuevo'
    if os.path.exists(temporal):
        os.remove(temporal)
    con = sqlite3.connect(temporal)
    con.executescript('''
        PRAGMA journal_mode = OFF; PRAGMA synchronous = OFF; PRAGMA temp_store = MEMORY;
        CREATE TABLE ruc (ruc INTEGER, nombre TEXT, estado TEXT, condicion TEXT, ubigeo TEXT, tipo_via TEXT,
            nombre_via TEXT, codigo_zona TEXT, tipo_zona TEXT, numero TEXT, interior TEXT, lote TEXT,
            departamento TEXT, manzana TEXT, kilometro TEXT);
        CREATE TABLE meta (clave TEXT PRIMARY KEY, valor TEXT);
    ''')
    sql = 'INSERT INTO ruc VALUES ({})'.format(','.join('?' * len(COLUMNAS)))
    with zipfile.ZipFile(ruta_zip) as z:
        info = z.infolist()[0]
        total = info.file_size or 1
        with z.open(info) as crudo:
            texto = io.TextIOWrapper(crudo, encoding='latin-1', newline='')
            texto.readline()  # cabecera
            lote, n, leidos = [], 0, 0
            for linea in texto:
                leidos += len(linea)
                campos = linea.rstrip('\r\n').split('|')
                if len(campos) < len(COLUMNAS) or not campos[0].isdigit():
                    continue
                campos = [None if c in ('-', '') else c.strip() for c in campos[:len(COLUMNAS)]]
                campos[0] = int(campos[0])
                lote.append(campos)
                if len(lote) >= 100000:
                    con.executemany(sql, lote)
                    n += len(lote)
                    lote = []
                    _set(progreso=leidos / total, mensaje='Importando: {:,} registros'.format(n))
            if lote:
                con.executemany(sql, lote)
                n += len(lote)
    _set(mensaje='Creando índice (puede tardar un par de minutos)…')
    con.execute('CREATE INDEX idx_ruc ON ruc (ruc)')
    con.executemany('INSERT INTO meta VALUES (?, ?)', [
        ('registros', str(n)), ('actualizado', time.strftime('%Y-%m-%d %H:%M')), ('fecha_sunat', fecha_sunat)])
    con.commit()
    con.close()
    os.replace(temporal, ruta_db)
    return n


def _trabajo():
    try:
        _set(fase='descargando', progreso=0, error=None, mensaje='Conectando con SUNAT…')
        fecha = _descargar()
        _set(fase='importando', progreso=0, mensaje='Importando…')
        n = importar_zip(ZIP, DB, fecha)
        os.remove(ZIP)  # ya no hace falta y ocupa ~400 MB
        _set(fase='listo', progreso=1, mensaje='Padrón actualizado: {:,} registros'.format(n))
    except Exception as e:  # noqa: BLE001 — se muestra al usuario
        _set(fase='error', error=str(e), mensaje='Falló la actualización')


def actualizar():
    """Lanza la descarga + importación en segundo plano. Devuelve False si ya hay una en curso."""
    if _estado['fase'] in ('descargando', 'importando'):
        return False
    threading.Thread(target=_trabajo, daemon=True).start()
    return True


# ---------------- Consultas ----------------

class SinPadron(Exception):
    pass


def buscar(ruc: str):
    if not os.path.exists(DB):
        raise SinPadron()
    con = sqlite3.connect('file:{}?mode=ro'.format(DB), uri=True)
    con.row_factory = sqlite3.Row
    fila = con.execute('SELECT * FROM ruc WHERE ruc = ?', (int(ruc),)).fetchone()
    con.close()
    if not fila:
        return None
    d = dict(fila)
    d['ruc'] = str(d['ruc'])
    partes = [d['tipo_via'], d['nombre_via'], d['numero'] and 'NRO. ' + d['numero'], d['interior'] and 'INT. ' + d['interior'],
              d['departamento'] and 'DPTO. ' + d['departamento'], d['manzana'] and 'MZA. ' + d['manzana'],
              d['lote'] and 'LOTE ' + d['lote'], d['kilometro'] and 'KM. ' + d['kilometro'], d['codigo_zona'], d['tipo_zona']]
    d['direccion'] = ' '.join(p for p in partes if p) or None
    return d
