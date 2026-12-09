"""Gemelo v21: EIEL (Encuesta de Infraestructura y Equipamientos Locales) de las islas que no son Tenerife, para dar
nombre a las secciones (capas MUNICIPIOS y NUCLEOS). Fuente: exportador UNIFICA del Gobierno de Canarias.

    python scripts/descargar_eiel_islas.py

Cada cabildo tiene años distintos; se baja el más reciente (consultado el 09-12-2026 en la página del exportador):
Fuerteventura 2012, Lanzarote 2019, Gran Canaria 2024, La Gomera 2011, El Hierro 2014, La Palma 2023.
Salida: datos/EIEL_Canarias_<isla>/raw/EIEL_<año>_<INE>.zip (+ .url), SHA256SUMS y filas en 00_REGISTRO_DESCARGAS.csv.
No vuelve a bajar lo que ya está.
"""
import csv, datetime as dt, hashlib, json, sys, time, urllib.parse, urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).parent))
from ambito import ISLAS  # noqa: E402

URL = "https://www3.gobiernodecanarias.org/aplicaciones/unifica/Transparencia/ExportShape/ExportarShape"
CAB = {"Fuerteventura": ("1", "2012", "FV"), "Lanzarote": ("2", "2019", "LZ"), "Gran Canaria": ("3", "2024", "GC"),
       "La Gomera": ("4", "2011", "LG"), "El Hierro": ("5", "2014", "EH"), "La Palma": ("6", "2023", "LP")}
REG = BASE / "00_REGISTRO_DESCARGAS.csv"


def post(datos):
    req = urllib.request.Request(URL, data=urllib.parse.urlencode(datos).encode(), method="POST",
                                 headers={"User-Agent": "Mozilla/5.0 (gemelo PENSARes)", "X-Requested-With": "XMLHttpRequest"})
    return urllib.request.urlopen(req, timeout=300).read()


for isla, (cab, anyo, etq) in CAB.items():
    raw = BASE / f"datos/EIEL_Canarias_{etq}/raw"
    raw.mkdir(parents=True, exist_ok=True)
    for m in ISLAS[isla]:
        f = raw / f"EIEL_{anyo}_{m}.zip"
        if f.exists():
            continue
        r = json.loads(post({"userid": str(int(time.time() * 1000)), "ejercicio": anyo, "cabildo": cab, "municipio": m,
                             "infraestructuras": "MUNICIPIOS@NUCLEOS", "bGeograficas": "true", "bDescripciones": "true"}))
        fich = r.get("fichero")
        if not fich:
            print(f"{isla} {m}: sin fichero ({str(r)[:200]})")
            continue
        url = "https://www3.gobiernodecanarias.org" + fich
        b = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=300).read()
        f.write_bytes(b)
        (raw / f"{f.stem}.url").write_text(url + "\n")
        h = hashlib.sha256(b).hexdigest()
        with open(raw / "SHA256SUMS", "a") as s:
            s.write(f"{h}  {f.name}\n")
        with open(REG, "a", newline="") as s:
            csv.writer(s).writerow([f"EIEL_Canarias_{etq}", str(f.relative_to(BASE)), "UNIFICA ExportarShape (POST)",
                                    f"Gobierno de Canarias, UNIFICA - EIEL {anyo}",
                                    "Aviso legal del Gobierno de Canarias (reutilizacion con cita)",
                                    dt.datetime.now().isoformat(timespec="seconds"), len(b), h])
        print(f"{isla} {m}: {len(b):,} bytes")
