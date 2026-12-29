"""Gemelo SC-LL v8: sombra digital. Fuentes que entran solas y actualizan el estado del gemelo sin intervencion.

    python scripts/sombra_digital.py              # todas las fuentes
    python scripts/sombra_digital.py avisos       # solo una (censo | renta | avisos | seccionado | catastro | incendios | puertos)

Fuentes (todas abiertas y sin clave):
  censo   INE, Censo anual de poblacion, tablas 66795 (provincia 38) y 66779 (provincia 35), por seccion: poblacion de 16+ y relacion con la
          actividad (ocupados, parados, pensionistas, estudiantes, otra inactividad). Anual (dato a 1 de enero).
  renta   INE, Atlas de distribucion de renta de los hogares (ADRH), tablas 31187 (prov. 38) y 31151 (prov. 35): renta
          neta media por persona y por hogar, media y mediana por unidad de consumo. Anual.
  avisos  AEMET, avisos Meteoalerta en formato CAP para Canarias (RSS CAP_AFAC65 + tar.gz con un XML por aviso).
          Cada aviso trae su poligono; se asigna a las secciones cuyo punto interior cae dentro. Diario o mas.
  v30:
  seccionado  INE: comprueba si ya esta publicado el seccionado de 2025 o posterior (solo HEAD). Semanal.
  catastro    Catastro INSPIRE edificios, servicio ATOM mensual: fecha de cada municipio y cuales han cambiado. Semanal.
  incendios   EFFIS (Copernicus): areas quemadas del ano en Canarias y secciones que tocan. Diario.
  puertos     Puertos del Estado (THREDDS): series de boyas y mareografos de Canarias y su ultimo fichero. Semanal.
  aire        Gobierno de Canarias: calidad del aire en tiempo real (ICA por estacion); la seccion toma la estacion mas
              cercana (< 10 km) y, si esta desfavorable o peor, cuenta hoy como peligro de calidad del aire. Diario.
  v46:
  calor       AEMET, prediccion horaria por municipio (XML): calor sentido (UTCI) al sol y a la sombra, hoy y manana,
              en las 29 zonas de Pasea tu clima (fisica de Pasea en calor_calle.py). Diario.

Por cada fuente:
  1. descarga a datos/sombra/<fuente>/raw/<AAAAMMDDTHHMM>_<fichero>, anota SHA-256 en SHA256SUMS y una fila en
     00_REGISTRO_DESCARGAS.csv. Si el contenido es identico a la ultima descarga, no se guarda copia nueva.
  2. extrae el ambito (GEMELO_AMBITO, por defecto TF: 595 secciones) a processed/sombra_<fuente>_<ambito>_<periodo>.csv
  3. actualiza simulador/sombra.json, que lee el simulador al abrirse (estado actual y frescura de cada fuente).
Programacion sugerida en el Mac (launchd o cron): avisos cada 3 h; censo y renta una vez al mes (el script solo
cambia algo cuando el INE publica un ano nuevo).
"""
import datetime as dt
import hashlib
import io
import json
import re
import sys
import tarfile
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely.geometry import Point, Polygon

BASE = Path(__file__).resolve().parents[1]
RAW = BASE / "datos/sombra"
OUT = BASE / "processed"
SIM = BASE / "simulador"
REG = BASE / "00_REGISTRO_DESCARGAS.csv"
AHORA = dt.datetime.now(dt.timezone.utc)
SELLO = AHORA.strftime("%Y%m%dT%H%M")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ambito import ETQ, MUNIS  # noqa: E402


def _nm(n):
    """Nombre de municipio comparable: «Rosario, El» -> «el rosario», sin tildes."""
    import unicodedata
    m = re.match(r"^(.*), (El|La|Los|Las)$", n.strip())
    n = f"{m.group(2)} {m.group(1)}" if m else n
    return "".join(c for c in unicodedata.normalize("NFD", n.lower()) if unicodedata.category(c) != "Mn")


MUN = {_nm(v): k for k, v in MUNIS.items()}   # nombre INE normalizado -> código
INE = "https://servicios.ine.es/wstempus/js/ES/DATOS_TABLA/{}?nult={}&tip=A"
RSS = "https://www.aemet.es/documentos_d/eltiempo/prediccion/avisos/rss/CAP_AFAC65_RSS.xml"
# fenomeno Meteoalerta -> peligro del simulador (None: se muestra, pero no entra en el eje de peligro)
FEN = {"CO": "costa", "TA": "calor", "PR": "arpsi", "TO": "arpsi", "VI": None, "VS": "aire", "NE": None,   # VS: polvo en suspension (calidad del aire, v18)
       "TI": None, "GA": None, "FG": None, "RI": None, "AV": None}


def bajar(url, timeout=180):
    req = urllib.request.Request(url, headers={"User-Agent": "PENSARes-gemelo/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def guardar(fuente, nombre, datos, url, origen, licencia):
    """Guarda el bruto si es nuevo; devuelve (ruta, nuevo)."""
    d = RAW / fuente / "raw"
    d.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha256(datos).hexdigest()
    sums = d / "SHA256SUMS"
    previos = sums.read_text().splitlines() if sums.exists() else []
    for ln in previos:
        if ln.startswith(h) and ln.split("  ", 1)[1].endswith("_" + nombre):
            return d / ln.split("  ", 1)[1], False
    f = d / f"{SELLO}_{nombre}"
    f.write_bytes(datos)
    with open(sums, "a") as s:
        s.write(f"{h}  {f.name}\n")
    fila = pd.DataFrame([dict(dataset=f"sombra_{fuente}", fichero=str(f.relative_to(BASE)), url=url, fuente=origen,
                              licencia=licencia, fecha=AHORA.strftime("%Y-%m-%dT%H:%M:%S"), bytes=len(datos),
                              sha256=h)])
    fila.to_csv(REG, mode="a", header=not REG.exists(), index=False)
    return f, True


def secciones():
    """Secciones del simulador (datos.json, EPSG:32628), que ya incluyen las nuevas del seccionado 2024 (v18);
    si no esta, el gpkg del gemelo (seccionado canonico)."""
    fd = SIM / "datos.json"
    if fd.exists():
        from shapely.geometry import MultiPolygon, Polygon as Pol
        S = json.load(open(fd))["secciones"]
        geo = [MultiPolygon([Pol(r) for r in s["anillos"]]).buffer(0) for s in S]
        return gpd.GeoDataFrame({"CUSEC": [s["CUSEC"] for s in S]}, geometry=geo, crs=32628)
    return gpd.read_file(sorted(OUT.glob(f"gemelo_{ETQ}_v2_*.gpkg"))[-1])[["CUSEC", "geometry"]]


def ine_tabla(fuente, tabla, nult):
    url = INE.format(tabla, nult)
    datos = bajar(url, 300)
    f, nuevo = guardar(fuente, f"ine_{tabla}.json", datos, url, "INE (servicios.ine.es, API Tempus)",
                       "INE, reutilizacion con cita de la fuente")
    return json.loads(datos), f, nuevo


# v21: una tabla por provincia; solo se piden las de las provincias del ambito (38 Santa Cruz de Tenerife, 35 Las Palmas)
TABLAS = {"censo": {"38": 66795, "35": 66779}, "renta": {"38": 31187, "35": 31151}}


def ine_tablas(fuente, nult):
    provs = sorted({m[:2] for m in MUNIS})
    d, fs, nuevo = [], [], False
    for pr in provs:
        x, f, n = ine_tabla(fuente, TABLAS[fuente][pr], nult)
        d += x
        fs.append(f.name)
        nuevo = nuevo or n
    return d, ", ".join(fs), nuevo, " y ".join(str(TABLAS[fuente][p]) for p in provs)


def censo(estado):
    d, f, nuevo, tab = ine_tablas("censo", 2)
    filas = []
    pat = re.compile(r"(.+?) sección (\d{5})\. 16 y más años\. (.+?)\. Total\. Total\. Dato base")
    for s in d:
        m = pat.match(s["Nombre"])
        if not m or _nm(m.group(1)) not in MUN:
            continue
        ine = MUN[_nm(m.group(1))]
        for x in s["Data"]:
            filas.append((ine + m.group(2), x["Anyo"], m.group(3), x["Valor"]))
    t = pd.DataFrame(filas, columns=["CUSEC", "anyo", "situacion", "valor"])
    t = t.pivot_table(index=["CUSEC", "anyo"], columns="situacion", values="valor").reset_index()
    ren = {"Total": "pob16", "Ocupado/a": "ocupados", "Parado/a": "parados", "Estudiante": "estudiantes",
           "Perceptor/a pensión de incapacidad, jubilación, prejubilación": "pensionistas",
           "Otra situación de inactividad": "otra_inactividad"}
    t = t.rename(columns=ren)
    t["tasa_paro"] = (100 * t.parados / (t.ocupados + t.parados)).round(1)
    ult = int(t.anyo.max())
    u = t[t.anyo == ult]
    OUT.mkdir(exist_ok=True)
    u.to_csv(OUT / f"sombra_censo_{ETQ}_{ult}.csv", index=False)
    print(f"censo: año {ult}, {len(u)} secciones del ámbito; bruto {'nuevo' if nuevo else 'sin cambios'} ({f})")
    estado["fuentes"]["censo"] = {"nombre": f"INE, Censo anual de población (tabla {tab})", "periodo": ult,
                                  "consulta": AHORA.isoformat(timespec="minutes"), "cambio": nuevo}
    nuevas = sorted(set(u.CUSEC) - set(secciones().CUSEC))
    if nuevas:   # el INE ha cambiado el seccionado: secciones sin geometria en el gemelo (hay que actualizarla)
        print(f"  AVISO: {len(nuevas)} secciones del INE que no estan en el gemelo (seccionado nuevo): {nuevas}")
    estado["fuentes"]["censo"]["secciones_nuevas"] = [{"CUSEC": c, "pob16": int(u[u.CUSEC == c].pob16.iloc[0])} for c in nuevas]
    for r in u.itertuples():
        e = estado["secciones"].setdefault(r.CUSEC, {})
        e.update(pob16=int(r.pob16), tasa_paro=None if pd.isna(r.tasa_paro) else float(r.tasa_paro), anyo_censo=ult)


def renta(estado):
    d, f, nuevo, tab = ine_tablas("renta", 2)
    filas = []
    pat = re.compile(r"(.+?) sección (\d{5})\. Dato base\. (.+?)\.\s*$")
    for s in d:
        m = pat.match(s["Nombre"].strip())
        if not m or _nm(m.group(1)) not in MUN:
            continue
        ine = MUN[_nm(m.group(1))]
        for x in s["Data"]:
            if x.get("Valor") is not None:
                filas.append((ine + m.group(2), x["Anyo"], m.group(3), x["Valor"]))
    t = pd.DataFrame(filas, columns=["CUSEC", "anyo", "indicador", "valor"])
    t = t.pivot_table(index=["CUSEC", "anyo"], columns="indicador", values="valor").reset_index()
    t = t.rename(columns={"Renta neta media por persona": "renta_persona", "Renta neta media por hogar": "renta_hogar",
                          "Media de la renta por unidad de consumo": "renta_media_uc",
                          "Mediana de la renta por unidad de consumo": "renta_mediana_uc"})
    ult = int(t.anyo.max())
    u = t[t.anyo == ult]
    u.to_csv(OUT / f"sombra_renta_{ETQ}_{ult}.csv", index=False)
    print(f"renta: año {ult}, {len(u)} secciones; bruto {'nuevo' if nuevo else 'sin cambios'} ({f})")
    estado["fuentes"]["renta"] = {"nombre": f"INE, Atlas de distribución de renta de los hogares (tabla {tab})",
                                  "periodo": ult, "consulta": AHORA.isoformat(timespec="minutes"), "cambio": nuevo}
    for r in u.itertuples():
        if not pd.isna(r.renta_mediana_uc):
            estado["secciones"].setdefault(r.CUSEC, {}).update(renta_mediana_uc=float(r.renta_mediana_uc), anyo_renta=ult)


def avisos(estado):
    rss = bajar(RSS, 60)
    m = re.search(rb"https://[^<]+AFAC65\.tar\.gz", rss)
    if not m:
        sys.exit("No encuentro el estado completo de avisos en el RSS de AEMET")
    url = m.group(0).decode()
    tgz = bajar(url, 120)
    f, nuevo = guardar("avisos", url.rsplit("/", 1)[1], tgz, url, "AEMET, avisos Meteoalerta (CAP)",
                       "AEMET, reutilizacion con cita (https://www.aemet.es/es/nota_legal)")
    ns = {"c": "urn:oasis:names:tc:emergency:cap:1.2"}
    sec = secciones()
    pts = sec.geometry.to_crs(4326).representative_point()
    vig = {}
    with tarfile.open(fileobj=io.BytesIO(tgz)) as tar:
        for mi in tar.getmembers():
            if not mi.isfile():
                continue
            x = ET.parse(tar.extractfile(mi)).getroot()
            tipo = x.findtext("c:msgType", namespaces=ns)
            enviado = x.findtext("c:sent", namespaces=ns)
            info = next((i for i in x.findall("c:info", ns) if i.findtext("c:language", namespaces=ns) == "es-ES"), None)
            if info is None:
                continue
            fen = (info.findtext("c:eventCode/c:value", namespaces=ns) or ";").split(";")
            nivel = next((p.findtext("c:value", namespaces=ns) for p in info.findall("c:parameter", ns)
                          if p.findtext("c:valueName", namespaces=ns) == "AEMET-Meteoalerta nivel"), "")
            for a in info.findall("c:area", ns):
                zona = a.findtext("c:geocode/c:value", namespaces=ns)
                clave = (zona, fen[0])
                if clave in vig and vig[clave]["enviado"] >= enviado:
                    continue
                poly = a.findtext("c:polygon", namespaces=ns) or ""
                ll = [tuple(map(float, q.split(","))) for q in poly.split()]
                dentro = []
                if len(ll) >= 3:
                    P = Polygon([(lo, la) for la, lo in ll])
                    dentro = [sec.CUSEC.iloc[i] for i, p in enumerate(pts) if P.contains(p)]
                vig[clave] = dict(enviado=enviado, tipo=tipo, zona=zona, zona_nombre=a.findtext("c:areaDesc", namespaces=ns),
                                  fenomeno=fen[0], fenomeno_nombre=fen[1] if len(fen) > 1 else fen[0], nivel=nivel,
                                  inicio=info.findtext("c:onset", namespaces=ns), fin=info.findtext("c:expires", namespaces=ns),
                                  titular=info.findtext("c:headline", namespaces=ns),
                                  descripcion=info.findtext("c:description", namespaces=ns),
                                  peligro=FEN.get(fen[0]), secciones=dentro)
    ahora = AHORA.isoformat()
    lista = [v for v in vig.values() if v["tipo"] != "Cancel" and v["nivel"] not in ("verde", "") and (v["fin"] or "") > ahora]
    todos = sorted(lista, key=lambda v: (v["inicio"], v["zona_nombre"]))
    amb = [v for v in todos if v["secciones"]]
    pd.DataFrame(todos).drop(columns="secciones").assign(n_secciones=[len(v["secciones"]) for v in todos]) \
        .to_csv(OUT / f"sombra_avisos_Canarias_{SELLO}.csv", index=False) if todos and nuevo else None
    print(f"avisos: {len(todos)} en vigor o previstos en Canarias; {len(amb)} afectan al ámbito; "
          f"bruto {'nuevo' if nuevo else 'sin cambios'} ({f.name})")
    estado["fuentes"]["avisos"] = {"nombre": "AEMET, avisos Meteoalerta (CAP, Canarias)", "periodo": url.rsplit("_", 2)[-2],
                                   "consulta": AHORA.isoformat(timespec="minutes"), "cambio": nuevo,
                                   "en_canarias": len(todos)}
    estado["avisos"] = [{k: v[k] for k in ("fenomeno", "fenomeno_nombre", "nivel", "zona_nombre", "inicio", "fin",
                                            "titular", "descripcion", "peligro", "secciones")} for v in amb]


# --- v30: fuentes nuevas. Todas guardan el bruto (SHA256SUMS y registro) aunque luego no se entienda el formato. ---

def _ctx_aia(host):
    """www.ine.es y otros servidores de la FNMT no envían el certificado intermedio. Se completa la cadena como hace un
    navegador: se lee la URL del emisor (AIA) del certificado del servidor, se descarga el intermedio y se verifica la
    cadena completa contra las raíces del sistema. No se desactiva ninguna comprobación: si el intermedio no encadena con
    una raíz de confianza, la conexión falla igual."""
    import ssl
    import subprocess
    pem = ssl.get_server_certificate((host, 443), timeout=30)   # solo para leer el AIA; no se confía en él
    txt = subprocess.run(["openssl", "x509", "-noout", "-text"], input=pem.encode(), capture_output=True, check=True).stdout.decode()
    m = re.search(r"CA Issuers - URI:(\S+)", txt)
    if not m:
        raise RuntimeError(f"{host}: el certificado no trae la URL del emisor (AIA)")
    der = bajar(m.group(1), 60)
    inter = der.decode() if der.lstrip().startswith(b"-----BEGIN") else ssl.DER_cert_to_PEM_cert(der)
    ctx = ssl.create_default_context()
    if hasattr(ssl, "VERIFY_X509_PARTIAL_CHAIN"):
        ctx.verify_flags &= ~ssl.VERIFY_X509_PARTIAL_CHAIN   # el intermedio no es ancla: la cadena ha de llegar a una raíz
    ctx.load_verify_locations(cadata=inter)
    return ctx


def pedir(url, timeout=120, metodo="GET"):
    """Como bajar(), pero si falla la cadena TLS la completa con _ctx_aia(). Devuelve (código, bytes)."""
    import ssl
    import urllib.error
    from urllib.parse import urlparse
    req = urllib.request.Request(url, method=metodo, headers={"User-Agent": "PENSARes-gemelo/1.0"})
    for intento in (0, 1):
        try:
            ctx = None if intento == 0 else _ctx_aia(urlparse(url).hostname)
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
                return r.status, (r.read() if metodo == "GET" else b"")
        except urllib.error.HTTPError as e:
            return e.code, b""
        except urllib.error.URLError as e:
            if intento == 0 and isinstance(e.reason, ssl.SSLCertVerificationError):
                continue
            raise


def seccionado(estado):
    """INE: ¿ha publicado ya el seccionado del año siguiente al que usa el gemelo (2024)? Solo comprueba que existe
    (HEAD); la descarga e integración se hace en el Mac (secciones_nuevas_2024.py), porque pesa cientos de MB."""
    previo = estado["fuentes"].get("seccionado", {})
    hay = {}
    for y in range(2025, AHORA.year + 2):
        url = f"https://www.ine.es/prodyser/cartografia/seccionado_{y}.zip"
        try:
            cod, _ = pedir(url, 20, "HEAD")
        except Exception as e:   # desde los servidores de GitHub www.ine.es a veces no contesta: se anota y se sigue
            raise RuntimeError(f"www.ine.es no contesta ({e}); el aviso de secciones nuevas del censo sigue funcionando")
        hay[y] = cod
    pub = [y for y, c in hay.items() if c == 200]
    print(f"seccionado: códigos {hay}; publicado(s) {pub or 'ninguno nuevo'}")
    estado["fuentes"]["seccionado"] = {"nombre": "INE, cartografía de secciones censales (seccionado)",
                                       "periodo": max(pub) if pub else 2024, "en_gemelo": 2024,
                                       "consulta": AHORA.isoformat(timespec="minutes"),
                                       "cambio": bool(pub) and max(pub) != previo.get("periodo"),
                                       "url": f"https://www.ine.es/prodyser/cartografia/seccionado_{max(pub)}.zip" if pub else None}


ATOM = "{http://www.w3.org/2005/Atom}"
CATASTRO = "https://www.catastro.hacienda.gob.es/INSPIRE/buildings/ES.SDGC.BU.atom.xml"


def catastro(estado):
    """Catastro INSPIRE (edificios): el servicio ATOM se regenera cada mes, con la fecha de cada municipio. Se anota qué
    municipios del ámbito han cambiado desde la última consulta; volver a construir edificios_3d es un paso del Mac."""
    cod, raiz = pedir(CATASTRO, 120)
    if cod != 200:
        raise RuntimeError(f"ATOM de Catastro: HTTP {cod}")
    guardar("catastro", "ES.SDGC.BU.atom.xml", raiz, CATASTRO, "Dirección General del Catastro (INSPIRE, ATOM)",
            "Catastro, licencia de uso libre con cita (https://www.catastro.hacienda.gob.es/aviso_legal.htm)")
    provs = sorted({m[:2] for m in MUNIS})
    feeds = {}
    for e in ET.fromstring(raiz).iter(ATOM + "entry"):
        for l in e.iter(ATOM + "link"):
            h = l.get("href", "")
            for pr in provs:
                if re.search(rf"(/{pr}/|_{pr}\.xml)", h) and h.endswith(".xml"):
                    feeds[pr] = h
    if not feeds:
        raise RuntimeError("no encuentro en el ATOM de Catastro las fuentes de las provincias " + ", ".join(provs))
    previo = estado["fuentes"].get("catastro", {}).get("municipios", {})
    mun = {}
    for pr, url in sorted(feeds.items()):
        cod, x = pedir(url, 120)
        if cod != 200:
            raise RuntimeError(f"ATOM de Catastro, provincia {pr}: HTTP {cod}")
        guardar("catastro", f"atom_{pr}.xml", x, url, "Dirección General del Catastro (INSPIRE, ATOM)",
                "Catastro, licencia de uso libre con cita")
        for e in ET.fromstring(x).iter(ATOM + "entry"):
            t = (e.findtext(ATOM + "title") or "").strip()
            m = re.match(r"(\d{5})\s*-?\s*(.+?)(?:\s+buildings?)?$", t, re.I)
            if not m:
                continue
            nombre = _nm(m.group(2).replace("-", " ").strip().title())
            ine = MUN.get(nombre) or next((k for n, k in MUN.items() if n.replace(" ", "") == nombre.replace(" ", "")), None)
            if ine:
                mun[ine] = (e.findtext(ATOM + "updated") or "")[:10]
    cambiados = sorted(k for k, v in mun.items() if previo.get(k) and previo[k] != v)
    print(f"catastro: {len(mun)} municipios del ámbito en el ATOM; cambiados desde la última consulta: {cambiados or 'ninguno'}")
    estado["fuentes"]["catastro"] = {"nombre": "Catastro INSPIRE, edificios (ATOM mensual)",
                                     "periodo": max(mun.values()) if mun else None,
                                     "consulta": AHORA.isoformat(timespec="minutes"), "cambio": bool(cambiados),
                                     "municipios": mun, "cambiados": cambiados,
                                     "sin_casar": len(MUNIS) - len(mun)}


EFFIS = "https://api.effis.emergency.copernicus.eu/rest/2/burntareas/current/?country=ES&ordering=-firedate&limit=500"
CAN_BBOX = (-18.5, 27.4, -13.2, 29.6)


def incendios(estado):
    """EFFIS (Copernicus): áreas quemadas cartografiadas del año en curso en España; se quedan las de Canarias y se
    asignan a las secciones que tocan. Solo informa (no entra en el eje de peligro)."""
    cod, x = pedir(EFFIS, 180)
    if cod != 200:
        raise RuntimeError(f"EFFIS: HTTP {cod}")
    f, nuevo = guardar("incendios", "effis_burntareas_ES.json", x, EFFIS, "EFFIS, Copernicus Emergency Management Service",
                       "Copernicus EMS, uso libre con cita (https://effis.jrc.ec.europa.eu/about-effis/data-license)")
    j = json.loads(x)
    filas = j.get("features") or j.get("results") or (j if isinstance(j, list) else [])
    from shapely.geometry import box, shape
    can = box(*CAN_BBOX)
    sec = secciones()
    sec4326 = sec.to_crs(4326)
    lista = []
    for r in filas:
        p = r.get("properties", r)
        g = r.get("geometry") or p.get("shape") or p.get("geometry")
        if isinstance(g, str):
            from shapely import wkt
            g = wkt.loads(g.split(";", 1)[-1])
        elif isinstance(g, dict):
            g = shape(g)
        if g is None or not g.intersects(can):
            continue
        dentro = sec4326[sec4326.intersects(g)].CUSEC.tolist()
        lista.append(dict(fecha=str(p.get("firedate") or p.get("FIREDATE") or "")[:10], ha=p.get("area_ha") or p.get("AREA_HA"),
                          lugar=p.get("commune") or p.get("COMMUNE") or p.get("province") or "", secciones=dentro))
    lista.sort(key=lambda v: v["fecha"], reverse=True)
    print(f"incendios: {len(filas)} áreas quemadas en España; {len(lista)} en Canarias; bruto {'nuevo' if nuevo else 'sin cambios'}")
    estado["fuentes"]["incendios"] = {"nombre": "EFFIS (Copernicus), áreas quemadas del año", "periodo": AHORA.year,
                                      "consulta": AHORA.isoformat(timespec="minutes"), "cambio": nuevo, "en_canarias": len(lista)}
    estado["incendios"] = lista


PUERTOS = "https://opendap.puertos.es/thredds/catalog.xml"
NOMBRES_CAN = re.compile(r"tenerife|canaria|palmas|la ?palma|lanzarote|fuerteventura|gomera|hierro|arrecife|granadilla|"
                         r"santa ?cruz|los cristianos|arinaga|rosario|tazacorte|san sebasti", re.I)


def puertos(estado):
    """Puertos del Estado (THREDDS): recorre el catálogo y anota las series de boyas y mareógrafos de Canarias y su
    último fichero. De momento solo informa: el nivel del mar observado servirá para contrastar la cota de inundación
    costera (PIMA) del gemelo."""
    ns = "{http://www.unidata.ucar.edu/namespaces/thredds/InvCatalog/v1.0}"
    from urllib.parse import urljoin
    vistos, est = set(), []

    def recorre(url, prof):
        if url in vistos or prof > 3 or len(vistos) > 60:
            return
        vistos.add(url)
        cod, x = pedir(url, 20)
        if cod != 200:
            return
        if prof == 0:
            guardar("puertos", "thredds_catalog.xml", x, url, "Puertos del Estado (THREDDS)",
                    "Puertos del Estado, uso libre con cita")
        r = ET.fromstring(x)
        for d in r.iter(ns + "dataset"):
            n = d.get("name", "")
            if NOMBRES_CAN.search(n) and d.get("urlPath"):
                est.append(dict(nombre=n, ruta=d.get("urlPath")))
        for c in r.iter(ns + "catalogRef"):
            t = c.get("{http://www.w3.org/1999/xlink}title", "")
            h = urljoin(url, c.get("{http://www.w3.org/1999/xlink}href", ""))
            if prof < 2 or NOMBRES_CAN.search(t):
                recorre(h, prof + 1)

    recorre(PUERTOS, 0)
    ult = {}
    for e in est:
        clave = re.sub(r"[_ ]?\d{6,8}.*$", "", e["nombre"])
        if clave not in ult or e["nombre"] > ult[clave]["nombre"]:
            ult[clave] = e
    print(f"puertos: {len(vistos)} catálogos recorridos; {len(ult)} series de Canarias")
    estado["fuentes"]["puertos"] = {"nombre": "Puertos del Estado, boyas y mareógrafos (THREDDS)",
                                    "periodo": AHORA.strftime("%Y-%m-%d"), "consulta": AHORA.isoformat(timespec="minutes"),
                                    "cambio": False, "series": sorted(ult.values(), key=lambda v: v["nombre"])[:40]}


AIRE_GC = "https://www3.gobiernodecanarias.org/calidadambiental/calidadaire/assets/data/realtime.json"
ICA_MAL = {"UNFAVOURABLE", "VERY_UNFAVOURABLE", "EXTREMELY_UNFAVOURABLE"}
ICA_KM = 10


def aire(estado):
    """Gobierno de Canarias, Red de Control y Vigilancia de la Calidad del Aire: datos horarios en tiempo real de sus
    estaciones con el índice de calidad del aire (ICA) por estación. Cada sección toma la estación activa con dato más
    cercana a menos de 10 km; si su ICA es desfavorable o peor, cuenta hoy como peligro de calidad del aire (como los
    avisos de polvo de AEMET). El bruto se guarda comprimido (gzip), unos 80 KB por consulta."""
    import gzip
    cod, x = pedir(AIRE_GC, 120)
    if cod != 200:
        raise RuntimeError(f"calidad del aire (Gobierno de Canarias): HTTP {cod}")
    j = json.loads(x)
    ref = j.get("referenceTimestamp", "")
    f, nuevo = guardar("aire", f"realtime_{ref[:13].replace(':', '')}.json.gz", gzip.compress(x, mtime=0), AIRE_GC,
                       "Gobierno de Canarias, Red de Control y Vigilancia de la Calidad del Aire (tiempo real)",
                       "Gobierno de Canarias, datos abiertos con cita de la fuente")
    est = [s for s in j.get("stations", []) if s.get("active") and (s.get("ica") or {}).get("icaValue") not in (None, "NO_DATA")]
    if not est:
        raise RuntimeError("ninguna estación activa con ICA")
    E = gpd.GeoDataFrame({"nombre": [s["name"] for s in est], "ica": [s["ica"]["icaValue"] for s in est],
                          "fecha": [s.get("temporalDate") for s in est],
                          "detalle": [{g["parameter"]: g["icaValue"] for g in s["ica"].get("signals", []) if g["icaValue"] != "NO_DATA"} for s in est]},
                         geometry=[Point(s["coordinates"]["longitude"], s["coordinates"]["latitude"]) for s in est], crs=4326).to_crs(32628)
    sec = secciones()
    pts = gpd.GeoDataFrame({"CUSEC": sec.CUSEC}, geometry=sec.geometry.representative_point(), crs=sec.crs)
    J = gpd.sjoin_nearest(pts, E, how="left", max_distance=ICA_KM * 1000, distance_col="d")
    J = J.drop_duplicates("CUSEC")
    n = 0
    for r in J.itertuples():
        e = estado["secciones"].setdefault(r.CUSEC, {})
        if isinstance(r.ica, str):
            e.update(ica=r.ica, ica_est=r.nombre, ica_km=round(r.d / 1000, 1), ica_detalle=r.detalle)
            n += r.ica in ICA_MAL
        else:
            for k in ("ica", "ica_est", "ica_km", "ica_detalle"):
                e.pop(k, None)
    malas = sorted({s["name"] for s in est if s["ica"]["icaValue"] in ICA_MAL})
    nh = serie_aire(j)
    print(f"aire: {len(est)} estaciones con ICA a las {ref}; desfavorables: {len(malas)}; secciones afectadas: {n}; "
          f"bruto {'nuevo' if nuevo else 'sin cambios'}; serie horaria: {nh} valores nuevos")
    estado["fuentes"]["aire"] = {"nombre": "Gobierno de Canarias, calidad del aire en tiempo real (ICA por estación)",
                                 "periodo": ref, "consulta": AHORA.isoformat(timespec="minutes"), "cambio": nuevo,
                                 "estaciones": len(est), "desfavorables": malas, "secciones_desfavorables": n, "km": ICA_KM}


AIRE_PAR = {"PM10", "PM25", "NO2", "O3", "SO2"}


def serie_aire(j):
    """Serie horaria propia (v31): cada consulta trae las últimas 24 h de cada estación; se guardan los valores de PM10,
    PM2,5, NO2, O3 y SO2 en datos/sombra/aire/horario_<AAAAMM>.csv (sin repetir estación-contaminante-hora). Con dos
    consultas al día la serie queda completa. Es la base de las medias anuales por estación (calidad del aire de fondo)."""
    P = {p["parameter"]["id"]: p["parameter"]["name"] for p in j.get("parameters", [])}
    N = {s["id"]: s["name"] for s in j.get("stations", [])}
    filas = [(x["stationId"], N.get(x["stationId"], ""), P.get(x["parameterId"]), x["timestamp"], x.get("temporalValue"),
              (x.get("temporalFlag") or {}).get("value"))
             for x in j.get("datasets", []) if P.get(x["parameterId"]) in AIRE_PAR and x.get("temporalValue") is not None]
    if not filas:
        return 0
    t = pd.DataFrame(filas, columns=["estacion_id", "estacion", "contaminante", "hora", "valor_ugm3", "marca"])
    d = RAW / "aire"
    d.mkdir(parents=True, exist_ok=True)
    nuevos = 0
    for mes, g in t.groupby(t.hora.str[:7].str.replace("-", "")):
        f = d / f"horario_{mes}.csv"
        if f.exists():
            v = pd.read_csv(f, dtype={"hora": str})
            clave = set(zip(v.estacion_id, v.contaminante, v.hora))
            g = g[[k not in clave for k in zip(g.estacion_id, g.contaminante, g.hora)]]
        if len(g):
            g.sort_values(["estacion_id", "contaminante", "hora"]).to_csv(f, mode="a", header=not f.exists(), index=False)
            nuevos += len(g)
    return nuevos


AEMET_H = "https://www.aemet.es/xml/municipios_h/localidad_h_{}.xml"


def calor(estado):
    """v46: calor sentido de hoy y mañana (UTCI al sol y a la sombra, de 8 a 20 h) en las zonas de «Pasea tu clima».
    Predicción horaria por municipio de AEMET (XML abierto, sin clave) y física de Pasea tu clima (calor_calle.py).
    Un valor por municipio de las zonas (simulador/pasea.json). El bruto se guarda comprimido (gzip), unos 4 KB."""
    import gzip
    from calor_calle import calor_zona, categoria, horas_aemet
    fp = SIM / "pasea.json"
    if not fp.exists():
        raise RuntimeError("falta simulador/pasea.json (v46)")
    Z = json.load(open(fp))["zonas"]
    muns = {}
    for z in Z:
        m = z["municipios"][0]
        muns.setdefault(m, []).append(z)
    out, nuevos, err = {}, 0, []
    for m, zs in sorted(muns.items()):
        url = AEMET_H.format(m)
        try:
            x = bajar(url, 60)
        except Exception as e:                       # un municipio caído no tira los demás
            err.append(f"{m}: {e}")
            continue
        _, nuevo = guardar("calor", f"localidad_h_{m}.xml.gz", gzip.compress(x, mtime=0), url,
                           "AEMET, predicción horaria por municipio (XML)",
                           "© AEMET. Autorizado el uso de la información y su reproducción citando a AEMET como autora")
        nuevos += nuevo
        lat = sum(z["lat"] for z in zs) / len(zs)
        lon = sum(z["lon"] for z in zs) / len(zs)
        el = re.search(rb"<elaborado>([^<]+)</elaborado>", x)
        H = calor_zona(horas_aemet(x), lat, lon)
        dias = sorted({h["fecha"] for h in H})[:2]
        H = [h for h in H if h["fecha"] in dias]
        if not H:
            err.append(f"{m}: sin horas de 8 a 20")
            continue
        mx = max(H, key=lambda h: h["utci_sol"])
        out[m] = dict(elaborado=el.group(1).decode() if el else None, zonas=[z["id"] for z in zs],
                      campos=["fecha", "hora", "t", "hr", "viento_ms", "nubes", "utci_sol", "utci_sombra"],
                      horas=[[h["fecha"], h["hora"], h["t"], h["hr"], h["viento"], h["nubes"], h["utci_sol"], h["utci_sombra"]] for h in H],
                      max_sol=mx["utci_sol"], max_hora=f'{mx["fecha"]} {mx["hora"]}:00', max_cat=categoria(mx["utci_sol"]))
    if not out:
        raise RuntimeError("ningún municipio con predicción: " + "; ".join(err))
    estado["calor_calle"] = dict(consulta=AHORA.isoformat(timespec="minutes"), municipios=out,
                                 metodo=("UTCI estimado en un punto tipo de calle (la mitad del cielo visible, asfalto) al sol y a la "
                                         "sombra, con la predicción horaria de AEMET del municipio y la física de Pasea tu clima; la "
                                         "nubosidad se aplica de forma aproximada. Orientativo: no es una medida."))
    print(f"calor: {len(out)} municipios, {len(Z)} zonas; brutos nuevos: {nuevos}" + (f"; fallos: {err}" if err else ""))
    estado["fuentes"]["calor"] = {"nombre": "AEMET, predicción horaria por municipio; calor sentido (UTCI) en las zonas de Pasea tu clima",
                                  "consulta": AHORA.isoformat(timespec="minutes"), "municipios": len(out), "cambio": bool(nuevos),
                                  **({"avisos": err} if err else {})}


FUENTES = {"censo": censo, "renta": renta, "avisos": avisos, "seccionado": seccionado, "catastro": catastro,
           "incendios": incendios, "puertos": puertos, "aire": aire, "calor": calor}

if __name__ == "__main__":
    pedidas = sys.argv[1:] or list(FUENTES)
    fs = SIM / "sombra.json"
    estado = json.load(open(fs)) if fs.exists() else {}
    estado.setdefault("fuentes", {})
    estado.setdefault("secciones", {})
    estado.setdefault("avisos", [])
    fallos = []
    for k in pedidas:
        try:
            FUENTES[k](estado)
        except Exception as e:                       # una fuente caida no bloquea las demas
            fallos.append(k)
            print(f"{k}: ERROR {e}")
            estado["fuentes"].setdefault(k, {})["error"] = f"{AHORA.isoformat(timespec='minutes')}: {e}"
    estado["actualizado"] = AHORA.isoformat(timespec="minutes")
    SIM.mkdir(exist_ok=True)
    json.dump(estado, open(fs, "w"), ensure_ascii=False, separators=(",", ":"))
    print(f"simulador/sombra.json: {fs.stat().st_size // 1024} KB" + (f"; fallaron: {fallos}" if fallos else ""))
    sys.exit(1 if fallos else 0)
