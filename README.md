# PENSARes · Gemelo digital multivulnerabilidad de Canarias

Simulador web que cruza los **peligros** (calor, inundación costera y pluvial, incendio forestal, geotecnia, calidad del aire)
con la **vulnerabilidad social** de las 1.392 secciones censales de Canarias (88 municipios de las siete islas), hoy y
en 2049 según el modelo PGI de cada isla y las proyecciones climáticas. La vulnerabilidad se puede medir con el índice compuesto
PENSARes o con los indicadores socioeconómicos y demográficos que se elijan, uno a uno o combinados, y cada indicador se
puede explorar por separado (reparto, municipios, secciones extremas, relación con otro indicador, descarga en CSV).
Incluye una vista 3D con los edificios del Catastro (por ahora, solo Tenerife).

**Web:** `https://<usuario>.github.io/<repositorio>/gemelo/` (y, desde la web del proyecto, `pensares.webs.ull.es/gemelo`).

## Qué hay en este repositorio

| Carpeta | Contenido |
|---|---|
| `simulador/` | La web del gemelo (HTML + datos JSON). Es lo que se publica en `/gemelo/`. |
| `scripts/` | `sombra_digital.py` (la sombra) y `ambito.py` (islas y municipios); el resto son los scripts de construcción, como referencia: necesitan los brutos del corpus. |
| `scripts/sombra_digital.py` | La «sombra digital»: descarga los avisos de AEMET y el censo y la renta del INE y actualiza `simulador/sombra.json`. |
| `datos/sombra/` | Brutos de cada descarga, con `SHA256SUMS`. Nunca se borran. |
| `processed/` | Tablas extraídas de la sombra (avisos, censo, renta). |
| `00_REGISTRO_DESCARGAS.csv` | Registro de cada descarga (fuente, URL, licencia, fecha, bytes, SHA-256). |
| `.github/workflows/publicar.yml` | Automatización: sombra dos veces al día y publicación en GitHub Pages. |
| `web/index.html` | Portada del sitio (redirige a `/gemelo/`). |

El corpus completo (brutos, procesamiento, scripts de construcción) está en el corpus PENSARes
(Google Drive `GEMELO_DIGITAL_SC_LL` y disco TOSHIBA); este repositorio solo contiene lo necesario para publicar la web
y mantener la sombra al día.

## Cómo se actualiza

- **Sola, dos veces al día** (07:43 y 19:43 UTC): avisos de AEMET. Los lunes por la mañana, también censo y renta del INE.
  Cada ejecución queda en el historial del repositorio (pestaña *Actions* y *commits*).
- **A mano:** pestaña *Actions* → *Sombra digital y publicación* → *Run workflow*.
- **Nueva versión del gemelo:** sustituir los ficheros de `simulador/` por los del corpus y subirlos a `main`;
  la web se vuelve a publicar sola en un par de minutos.

## Fuentes y licencias

INE (censo anual, ADRH), AEMET (avisos Meteoalerta), Dirección General del Catastro, Gobierno de Canarias
(RIESGOMAP, SIPU, GRAFCAN), Copernicus/CAMS, MITECO (ARPSI) y proyecciones climáticas, reutilizadas con cita de la
fuente según sus condiciones. El detalle de cada fuente está en la ficha de cada indicador del simulador y en el
`LEEME.md` del corpus.

Proyecto PENSARes — Universidad de La Laguna.
