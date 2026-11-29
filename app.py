"""Perú Datos: consultas de datos públicos del Perú desde fuentes oficiales.

Servidor local (Flask) que sirve la web app de static/index.html y una API JSON.
"""
import datetime
import json
import os

from flask import Flask, Response, request

from consulta import bcrp, bvl, documentos, padron, sbs

app = Flask(__name__, static_folder='static')
app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 0  # el navegador siempre carga la última versión de la web


def responder(datos, status=200):
    return Response(json.dumps(datos, ensure_ascii=False), status=status,
                    content_type='application/json; charset=utf-8')


def error(mensaje, status, **extra):
    return responder({'error': mensaje, **extra}, status)


def desde_fuente(funcion, *args, **kwargs):
    """Ejecuta una consulta a una fuente externa y convierte cualquier fallo en un 502 legible."""
    try:
        return responder(funcion(*args, **kwargs))
    except Exception as e:  # noqa: BLE001 — el mensaje se muestra al usuario
        return error('No se pudo consultar la fuente: {}'.format(e), 502)


def hoy():
    return datetime.date.today()


@app.get('/')
def inicio():
    return app.send_static_file('index.html')


# ---------- Tipo de cambio e indicadores (BCRP) ----------

@app.get('/api/cambio')
def tipo_cambio():
    return desde_fuente(bcrp.get_tipo_cambio, request.args.get('desde', ''), request.args.get('hasta', ''))


@app.get('/api/indicadores')
def indicadores():
    return responder(bcrp.get_resumen_indicadores())


@app.get('/api/indicadores/<codigo>')
def indicador(codigo):
    if codigo not in bcrp.INDICADORES:
        return error('Indicador desconocido', 404)
    return desde_fuente(bcrp.get_indicador, codigo, request.args.get('desde', ''), request.args.get('hasta', ''))


# ---------- RUC y DNI (padrón reducido de SUNAT, local) ----------

@app.get('/api/ruc/validar/<ruc>')
def validar_ruc(ruc):
    return responder(documentos.validar_ruc(ruc.strip()))


@app.get('/api/ruc/desde_dni/<dni>')
def ruc_desde_dni(dni):
    return responder(documentos.ruc_desde_dni(dni.strip()))


def buscar_en_padron(ruc):
    try:
        fila = padron.buscar(ruc)
    except padron.SinPadron:
        return error('Primero descarga el padrón de SUNAT.', 428, sin_padron=True)
    if not fila:
        return error('No figura en el padrón de SUNAT.', 404, no_encontrado=True)
    return responder(fila)


@app.get('/api/ruc/<numero>')
def consultar_ruc(numero):
    numero = numero.strip()
    if not (numero.isdigit() and len(numero) == 11):
        return error('El RUC debe tener 11 dígitos.', 400)
    return buscar_en_padron(numero)


@app.get('/api/dni/<numero>')
def consultar_dni(numero):
    """La persona aparece en el padrón solo si tiene RUC: 10 + DNI + dígito verificador."""
    calculo = documentos.ruc_desde_dni(numero.strip())
    if not calculo['valido']:
        return error(calculo['error'], 400)
    return buscar_en_padron(calculo['ruc'])


@app.get('/api/padron')
def estado_padron():
    return responder(padron.estado())


@app.get('/api/padron/remoto')
def padron_remoto():
    def info():
        tamano, fecha = padron.tamano_remoto()
        return {'bytes': tamano, 'fecha': fecha}
    return desde_fuente(info)


@app.post('/api/padron/actualizar')
def actualizar_padron():
    return responder({'iniciado': padron.actualizar(), **padron.estado()})


# ---------- AFP (boletines de la SBS) ----------

@app.get('/api/afp/comisiones')
def comisiones_afp():
    anio, mes = request.args.get('anio', type=int), request.args.get('mes', type=int)
    try:
        datos = sbs.comisiones(anio, mes) if anio and mes else sbs.comisiones()
    except Exception as e:  # noqa: BLE001
        return error('No se pudo consultar la fuente: {}'.format(e), 502)
    if not datos:
        return error('La SBS aún no publica las comisiones de ese mes.', 404)
    return responder(datos)


@app.get('/api/afp/valor-cuota')
def valor_cuota_afp():
    try:
        fondo = request.args.get('fondo', 2, type=int)
        meses = request.args.get('meses', 12, type=int)
        return responder(sbs.valor_cuota(fondo, meses))
    except ValueError as e:
        return error(str(e), 400)
    except Exception as e:  # noqa: BLE001
        return error('No se pudo consultar la fuente: {}'.format(e), 502)


# ---------- Bolsa de Valores de Lima ----------

@app.get('/api/bvl/mercado')
def bvl_mercado():
    return desde_fuente(bvl.mercado, request.args.get('sector', ''))


@app.get('/api/bvl/sectores')
def bvl_sectores():
    return desde_fuente(bvl.sectores)


@app.get('/api/bvl/indices')
def bvl_indices():
    return desde_fuente(bvl.indices)


@app.get('/api/bvl/resumen')
def bvl_resumen():
    return desde_fuente(bvl.resumen_dia)


@app.get('/api/bvl/historico/<nemonico>')
def bvl_historico(nemonico):
    desde = request.args.get('desde') or (hoy() - datetime.timedelta(days=365)).isoformat()
    hasta = request.args.get('hasta') or hoy().isoformat()
    return desde_fuente(bvl.historico, nemonico, desde, hasta)


@app.get('/api/bvl/intradia/<nemonico>')
def bvl_intradia(nemonico):
    return desde_fuente(bvl.intradia, nemonico, request.args.get('fecha') or hoy().isoformat())


@app.get('/api/bvl/empresas')
def bvl_empresas():
    return desde_fuente(bvl.buscar_empresas, request.args.get('q', ''), request.args.get('sector', ''))


@app.get('/api/bvl/empresa/<codigo>')
def bvl_empresa(codigo):
    return desde_fuente(bvl.empresa, codigo)


@app.get('/api/bvl/hechos')
def bvl_hechos():
    return desde_fuente(bvl.hechos_importancia, request.args.get('rpj', ''), request.args.get('desde', ''),
                        request.args.get('hasta', ''), request.args.get('pagina', 1, type=int))


if __name__ == '__main__':
    # Solo accesible desde esta computadora. Usa HOST=0.0.0.0 para abrirlo a tu red local.
    app.run(host=os.environ.get('HOST', '127.0.0.1'), port=int(os.environ.get('PORT', 5000)),
            debug=False, threaded=True)
