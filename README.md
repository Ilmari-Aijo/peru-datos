# Perú Datos

Web app local para consultar datos públicos del Perú **directamente de las fuentes oficiales**, sin servicios intermediarios ni tokens de terceros.

| Sección | Qué muestra | Fuente oficial |
|---|---|---|
| 💱 Tipo de cambio | Dólar y euro (compra/venta), histórico, conversor | [BCRP – API de series estadísticas](https://estadisticas.bcrp.gob.pe/estadisticas/series/ayuda/api) |
| 📈 Indicadores | Tasa de referencia, inflación, oro, cobre, bono a 10 años, reservas | BCRP |
| 📊 Bolsa de Valores de Lima | Cotizaciones del día, índices, fichas de empresas, dividendos, memorias, hechos de importancia | Servicios de datos que usa [bvl.com.pe](https://www.bvl.com.pe) |
| 🏦 AFP | Comisiones y prima de seguro, calculadora de descuentos, rentabilidad por fondo | Boletines FP-1232 y FP-1359 de la [SBS](https://www.sbs.gob.pe) |
| 🧾 Empresa por RUC | Razón social, estado, condición, domicilio fiscal; validador de RUC | [Padrón reducido del RUC](https://www2.sunat.gob.pe/padron_reducido_ruc.zip) de SUNAT |
| 🪪 Persona por DNI | Nombre de quien tiene RUC de persona natural (10 + DNI + dígito) | Padrón reducido de SUNAT |
| 🏛️ SUNARP | Accesos directos a los servicios oficiales | — |

## Requisitos

- Python 3.10 o superior

## Instalación

```bash
git clone https://github.com/<tu-usuario>/peru-datos.git
cd peru-datos
python -m venv .venv
```

Activa el entorno e instala las dependencias:

```bash
# Windows
.venv\Scripts\activate
# Linux / macOS
source .venv/bin/activate

pip install -r requirements.txt
```

## Uso

```bash
python app.py
```

Abre http://127.0.0.1:5000. El servidor solo acepta conexiones desde tu propia computadora; para abrirlo a tu red local usa la variable de entorno `HOST=0.0.0.0`. El puerto se cambia con `PORT`.

### Padrón de SUNAT (RUC y DNI)

Las consultas de RUC y DNI usan una copia local del padrón reducido que SUNAT publica cada día. La primera vez entra a **💾 Padrón SUNAT** en el menú y pulsa **Descargar padrón**:

- Descarga ~400 MB desde `www2.sunat.gob.pe` y crea `data/padron.db` (~1,7 GB, unos 18 millones de contribuyentes).
- Tarda unos minutos. Después las consultas son instantáneas y funcionan sin conexión.
- Pulsa **Actualizar padrón** cuando quieras datos al día.

### Boletines de la SBS

Los Excel de meses cerrados se guardan en `data/sbs/` y no se vuelven a descargar. Las peticiones a la SBS se limitan a una por segundo.

## Qué no incluye y por qué

- **Consulta de DNI en RENIEC**: RENIEC no ofrece una consulta pública; solo da acceso por convenio y con costo por consulta a entidades o empresas con RUC.
- **Actividad económica y representantes legales de un RUC**: no están en el padrón; solo en la consulta web de SUNAT, que exige captcha.
- **SUNARP**: no tiene API para privados y sus servicios exigen captcha.

Esta app no evade captchas ni sistemas anti-bots.

## API

La web app usa una API JSON que también puedes consultar directamente, por ejemplo:

| Ruta | Descripción |
|---|---|
| `GET /api/cambio?desde=AAAA-MM-DD&hasta=AAAA-MM-DD` | Tipo de cambio diario USD y EUR |
| `GET /api/indicadores` | Último valor de cada indicador |
| `GET /api/ruc/<ruc>` | Datos del padrón para un RUC |
| `GET /api/dni/<dni>` | Persona con RUC asociado a ese DNI |
| `GET /api/afp/comisiones` | Comisiones del último mes publicado |
| `GET /api/afp/valor-cuota?fondo=2&meses=12` | Valor cuota diario por AFP |
| `GET /api/bvl/mercado` | Cotizaciones del día en la BVL |

## Aviso

Los servicios de la BVL que usa la app no están documentados oficialmente y pueden cambiar sin aviso. Los datos se muestran tal como los publican las fuentes; verifícalos en la fuente oficial antes de tomar decisiones.

## Créditos

Inspirado en [consulta-peru](https://github.com/martinsam16/consulta-peru) de Martin Saman Arata, un proyecto anterior que reunía consultas de datos del Perú. Esta es una implementación nueva, con otras fuentes y otro código.

## Licencia

[MIT](LICENSE)
