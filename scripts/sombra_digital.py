"""Gemelo SC-LL v8: sombra digital. Fuentes que entran solas y actualizan el estado del gemelo sin intervencion.

    python scripts/sombra_digital.py              # todas las fuentes
    python scripts/sombra_digital.py avisos       # solo una (censo | renta | avisos)

Fuentes (todas abiertas y sin clave):
  censo   INE, Censo anual de poblacion, tablas 66795 (provincia 38) y 66779 (provincia 35), por seccion: poblacion de 16+ y relacion con la
          actividad (ocupados, parados, pensionistas, estudiantes, otra inactividad). Anual (dato a 1 de enero).
  renta   INE, Atlas de distribucion de renta de los hogares (ADRH), tablas 31187 (prov. 38) y 31151 (prov. 35): renta
          neta media por persona y por hogar, media y mediana por unidad de consumo. Anual.
  avisos  AEMET, avisos Meteoalerta en formato CAP para Canarias (RSS CAP_AFAC65 + tar.gz con un XML por aviso).
          Cada aviso trae su poligono; se asigna a las secciones cuyo punto interior cae dentro. Diario o mas.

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


FUENTES = {"censo": censo, "renta": renta, "avisos": avisos}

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
