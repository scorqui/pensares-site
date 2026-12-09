"""Gemelo v21: de Tenerife a Canarias. Añade a simulador/datos.json las secciones de las otras seis islas.

    GEMELO_AMBITO=CAN python scripts/capas_riesgo_secciones.py
    GEMELO_AMBITO=CAN python scripts/integrar_vulnerabilidad.py
    GEMELO_AMBITO=CAN GEMELO_SALIDA=<tmp>/datos_CAN_puente.json python scripts/puente_pgi.py
    python scripts/anadir_islas.py <tmp>/datos_CAN_puente.json
    python scripts/aire_por_seccion.py          # calidad del aire de las secciones nuevas (y las de siempre, igual)
    python scripts/nombres_secciones.py         # nombres (EIEL de todas las islas); los de Tenerife se conservan

Por qué así: las secciones de Tenerife (las 599 del simulador, con las 4 nuevas del seccionado 2024) se quedan tal
cual y en el mismo orden, porque los edificios 3D y las infraestructuras apuntan a ellas por su posición. Las de las
otras islas (793 del seccionado canónico) se añaden detrás, con las mismas columnas que calcula puente_pgi.py.
Además:
  - islas: isla -> municipios (La Graciosa va con Lanzarote);
  - municipios: los 88, con su nombre corto;
  - pgi: las filas del PGI v32 de las 7 islas (cada isla crece y cambia su pobreza según su propio modelo);
  - las capas que solo existen en Tenerife (calor, infraestructuras, 3D, suelo) siguen en cobertura.
Es idempotente: si las secciones ya están, las sustituye en su sitio.
"""
import json, sys
from pathlib import Path

import pandas as pd

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).parent))
from ambito import ISLAS, CORTO  # noqa: E402

SIM = BASE / "simulador/datos.json"
D = json.load(open(SIM, encoding="utf-8"))
P = json.load(open(sys.argv[1], encoding="utf-8"))
TF = set(ISLAS["Tenerife"])
pos = {s["CUSEC"]: i for i, s in enumerate(D["secciones"])}
nuevas = [s for s in P["secciones"] if s["CUSEC"][:5] not in TF]
for s in nuevas:
    s.pop("calor", None)
    if s["CUSEC"] in pos:
        D["secciones"][pos[s["CUSEC"]]] = {**D["secciones"][pos[s["CUSEC"]]], **s}
    else:
        D["secciones"].append(s)
n_tf = sum(s["CUSEC"][:5] in TF for s in D["secciones"])
print(f"{n_tf} secciones de Tenerife (sin tocar) + {len(nuevas)} de las otras islas = {len(D['secciones'])}")

D["ambito"] = "CAN"
D["islas"] = ISLAS
D["municipios"] = {m: CORTO[m] for ms in ISLAS.values() for m in ms}
a = pd.read_csv(BASE / "datos/corpus_copias/PGI/PGI_archipielago_v32_20261129.csv", sep=";")
a = a[a.isla.isin(ISLAS)][["isla", "politica", "modo", "poblacion", "paro", "pobreza", "pib_pc_real", "turistas"]]
D["pgi"] = a.round(3).to_dict(orient="records")
D.pop("pgi_tenerife", None)
if "otras islas" not in D["fuente"]:
    D["fuente"] += ("; otras islas (v21): mismas fuentes y método, secciones del seccionado canónico del corpus; "
                    "PGI v32 por isla")
json.dump(D, open(SIM, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print("datos.json", SIM.stat().st_size // 1024, "KB;", len(D["pgi"]), "filas PGI")
