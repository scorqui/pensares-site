"""Gemelo v20: calidad del aire medida por sección (estación de la EEA más cercana, media 2019-2023).

    python scripts/aire_por_seccion.py

Entrada (copia del corpus PENSARes, ESP_EEA_calidad_aire):
  datos/corpus_copias/EEA_aire_por_seccion_2026_v1_20261122.parquet
    Para cada sección de España: media 2019-2023 de la estación más cercana de cualquier tipo (fondo, tráfico,
    industrial) y de la de fondo más cercana, con su código y distancia, para PM10, PM2,5, NO2, O3 y SO2. Solo
    estaciones con cobertura >= 75 % en al menos 3 de los 5 años (ver ESP_EEA_calidad_aire_LEEME.md).
Salida:
  simulador/datos.json: por sección, aire_<cont> (µg/m³), aire_<cont>_km (distancia a la estación) y
    aire_<cont>_est (código), con <cont> en no2, pm10, pm25, o3; estación de cualquier tipo.
  processed/aire_por_seccion_TF_v1_<fecha>.csv: la misma tabla, con la procedencia de cada fila.
Las secciones del gemelo que no están en la tabla de la EEA (seccionado distinto) toman los valores de la sección
con dato más cercana (centro a centro) y se marcan con aire_heredado. Idempotente.

No se usa CAMS (ESP_ISLAS_CAMS_Europa_por_unidad): en Tenerife da el mismo valor a todas las secciones (una sola
celda de 0,1° para la isla), así que no distingue unas secciones de otras.
"""
import datetime as dt
import json
from pathlib import Path

import pandas as pd
from shapely.geometry import MultiPolygon, Polygon

BASE = Path(__file__).resolve().parents[1]
ENT = BASE / "datos/corpus_copias/EEA_aire_por_seccion_2026_v1_20261122.parquet"
FD = BASE / "simulador/datos.json"
CONT = {"no2": "NO2", "pm10": "PM10", "pm25": "PM25", "o3": "O3"}

e = pd.read_parquet(ENT)
e["CUSEC"] = e.CUSEC.astype(str)
e = e.set_index("CUSEC")
D = json.load(open(FD))
S = D["secciones"]
cen = {s["CUSEC"]: MultiPolygon([Polygon(r) for r in s["anillos"]]).buffer(0).representative_point() for s in S}
con = [c for c in cen if c in e.index]
filas = []
for s in S:
    c = s["CUSEC"]
    src = c
    if c not in e.index:   # seccionado distinto: la sección con dato más cercana
        src = min(con, key=lambda k: cen[k].distance(cen[c]))
    r = e.loc[src]
    f = {"CUSEC": c, "fuente_CUSEC": src, "aire_heredado": src != c}
    for k, p in CONT.items():
        v, d, est = r[f"{p}_cualquiera_media_2019_2023"], r[f"{p}_cualquiera_dist_m"], r[f"{p}_cualquiera_estacion"]
        f[f"aire_{k}"] = None if pd.isna(v) else round(float(v), 2)
        f[f"aire_{k}_km"] = None if pd.isna(d) else round(float(d) / 1000, 2)
        f[f"aire_{k}_est"] = None if pd.isna(est) else str(est)
    filas.append(f)
    for k, v in f.items():
        if k.startswith("aire_"):
            s[k] = v
t = pd.DataFrame(filas)
hoy = dt.date.today().strftime("%Y%m%d")
out = BASE / f"processed/aire_por_seccion_{D.get('ambito', 'TF')}_v1_{hoy}.csv"
t.to_csv(out, index=False)
txt = " Calidad del aire: estación de la EEA más cercana, media 2019-2023 (EEA Air Quality, E1a validado)."
if txt.strip() not in D.get("fuente", ""):
    D["fuente"] = D.get("fuente", "").rstrip() + txt
json.dump(D, open(FD, "w"), ensure_ascii=False, separators=(",", ":"))
print(f"{len(S)} secciones; {int(t.aire_heredado.sum())} heredadas de la vecina: "
      f"{t[t.aire_heredado][['CUSEC', 'fuente_CUSEC']].values.tolist()}")
for k in CONT:
    print(f"  {k}: mediana {t[f'aire_{k}'].median():.1f} µg/m³, {t[f'aire_{k}_est'].nunique()} estaciones, "
          f"distancia mediana {t[f'aire_{k}_km'].median():.1f} km")
print(out.relative_to(BASE))
