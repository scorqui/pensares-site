"""Gemelo SC-LL v3: puente PGI (isla) -> seccion censal, y datos para el simulador web.

Que hace el puente (todo explicito y con parametros en el simulador):
  1. Demografia. El PGI da el cambio de poblacion de Tenerife 2019->2049 por politica y modo (aisladas/acopladas;
     PGI_archipielago_v32). Se reparte entre secciones con la tendencia relativa 2021-2024 de cada seccion
     (censo anual, poblacion 16+), con peso alfa: G_i = (1+g) * ((1+r_i)/(1+r_ambito))^(alfa*25/3), acotado a
     [0,5; 2] y reescalado para que el ambito crezca como la isla (hipotesis: el ambito mantiene su peso en Tenerife).
  2. Socioeconomico. La pobreza de Tenerife en 2049 (umbral nacional) frente a la del ano base (29,9 %, Canarias,
     informe PGI v22 sec. 4.16; la de Tenerife no esta publicada) escala crit_socioeconomico de la v12 con
     elasticidad eps: crit' = min(1, crit * (pobreza_2049/pobreza_base)^eps).
  3. Clima. El criterio climatico de la v12 se toma del escenario elegido (HIS, 12M, 12E, 58M, 58E).
  El compuesto se recalcula como media geometrica de los seis criterios (reproduce compuesto_geo_HIS de la v12,
  r = 0,99995). La vulnerabilidad alta se fija con el percentil del ANO BASE, de modo que las politicas que
  reducen la pobreza reducen el numero de secciones vulnerables (con umbral re-calculado no cambiaria nada).

Salidas:
  simulador/datos.json                        datos por seccion (geometria simplificada en UTM 28N) + tablas PGI
                                              + infraestructuras OSM (puntos) si existe processed/osm_infraestructuras_*
  processed/puente_pgi_SC_LL_v3_<fecha>.csv   resultados con los parametros por defecto, todas las politicas
"""
import datetime as dt
import json
from pathlib import Path
import geopandas as gpd
import numpy as np
import pandas as pd

BASE = Path(__file__).resolve().parents[1]
C = BASE / "datos/corpus_copias"
OUT = BASE / "processed"
SIM = BASE / "simulador"
SIM.mkdir(exist_ok=True)
# v21: GEMELO_SALIDA=<ruta> escribe en otro sitio (anadir_islas.py lo usa para no tocar el datos.json de Tenerife)
import os
SALIDA = Path(os.environ.get("GEMELO_SALIDA", SIM / "datos.json"))
HOY = dt.date.today().strftime("%Y%m%d")
POBREZA_BASE = 29.9
import sys; sys.path.insert(0, str(Path(__file__).parent))
from ambito import ETQ, MUNIS, CORTO
CRIT = ["crit_socioeconómico", "crit_riesgos", "crit_edificación", "crit_demográfico", "crit_accesibilidad"]
CLIMAS = ["HIS", "12M", "12E", "58M", "58E"]

g = gpd.read_file(sorted(OUT.glob(f"gemelo_{ETQ}_v2_*.gpkg"))[-1])
m = pd.read_csv(C / "PENSARes_secciones_v12_20261021_i04_multivulnerabilidad.csv", dtype={"CUSEC": str})
d = pd.read_csv(C / "PENSARes_secciones_v12_20261021_d02_censo_anual.csv", dtype={"CUSEC": str})
g = (g[[c for c in g.columns if not c.startswith(("crit_", "compuesto", "n_criterios", "tipologia"))]]
     .merge(m[["CUSEC"] + CRIT + [f"crit_climático_{k}" for k in CLIMAS] + ["compuesto_geo_HIS"]], on="CUSEC")
     .merge(d[["CUSEC", "CEN_act_total_21"]].rename(columns={"CEN_act_total_21": "pob16_2021"}), on="CUSEC"))
# v16: criterio socioeconomico con datos de 2024 (vulnerabilidad_2024.py) e indicadores para colorear el mapa
IND12 = ["edi_pct_viv_pre1980", "edi_pct_viv_altas_sin_ascensor", "edi_horas_sol_tarde", "dem_pct_hogares_unipersonales",
         "rie_pct_viv_incendio", "rie_pct_viv_ladera", "rie_pct_viv_inundacion", "rie_pct_viv_volcanico", "rie_pct_viv_sismico",
         "cli_noches_tropicales_HIS", "cli_noches_tropicales_58E", "cli_dias_ola_calor_HIS", "cli_dias_ola_calor_58E",
         "cli_isla_calor_nocturna", "acc_min_refugio_verde", "acc_min_refugio_interior", "eco_pct_bajo_10k_uc", "lab_tasa_paro"]
i01 = pd.read_csv(C / "PENSARes_secciones_v12_20261021_i01_indicadores_criterio.csv", dtype={"CUSEC": str})
g = g.merge(i01[["CUSEC"] + [c for c in IND12 if c not in g]], on="CUSEC", how="left")
fv = sorted(OUT.glob("vulnerabilidad_socio_2024_v*.csv"))
V24 = []
if fv:
    v = pd.read_csv(fv[-1], dtype={"CUSEC": str})
    V24 = [c for c in v if c != "CUSEC" and c != "cambio_socio" and not (c.startswith("compuesto_geo_") and c != "compuesto_geo_HIS_24")]
    g = g.merge(v[["CUSEC"] + V24], on="CUSEC", how="left")
    print("socioeconomico 2024:", fv[-1].name)

# --- PGI: Tenerife, cambio 2019-2049 ---
a = pd.read_csv(C / "PGI/PGI_archipielago_v32_20261129.csv", sep=";")
a = a[a.isla == "Tenerife"][["politica", "modo", "poblacion", "paro", "pobreza", "pib_pc_real", "turistas"]]
pgi = a.round(3).to_dict(orient="records")


def simular(pol, modo, clima="58M", alfa=0.5, eps=1.0, pct=75, pob_base=POBREZA_BASE):
    p = a[(a.politica == pol) & (a.modo == modo)].iloc[0]
    r = (g.pob16_2024 / g.pob16_2021.replace(0, np.nan)).fillna(1)
    r_amb = g.pob16_2024.sum() / g.pob16_2021.sum()
    rel = np.clip((r / r_amb) ** (alfa * 25 / 3), 0.5, 2)
    pob = g.pob16_2024 * (1 + p.poblacion / 100) * rel
    pob *= g.pob16_2024.sum() * (1 + p.poblacion / 100) / pob.sum()
    socio = np.minimum(1, g["crit_socioeconómico"] * (p.pobreza / pob_base) ** eps)
    crits = np.column_stack([socio] + [g[c] for c in CRIT[1:]] + [g[f"crit_climático_{clima}"]])
    comp = np.exp(np.log(np.clip(crits, 1e-6, None)).mean(axis=1))
    umbral = np.percentile(g.compuesto_geo_HIS, pct)
    return pob, comp, comp >= umbral


filas = []
for (pol, modo) in a[["politica", "modo"]].itertuples(index=False):
    pob, comp, va = simular(pol, modo)
    pn = g.peligro_nuevo.astype(bool)
    filas.append(dict(politica=pol, modo=modo, pob16_2049=round(pob.sum()), secciones_vul_alta=int(va.sum()),
                      secciones_muy_alta=int((va & pn).sum()), pob16_muy_alta_2049=round(pob[va & pn].sum()),
                      pob16_vul_alta_2049=round(pob[va].sum())))
res = pd.DataFrame(filas)
res.to_csv(OUT / f"puente_pgi_{ETQ}_v3_{HOY}.csv", index=False)
print(res.to_string(index=False))

# --- datos para el simulador ---
cols = (["CUSEC", "pob16_2021", "pob16_2024", "compuesto_geo_HIS", "eco_renta_mediana_uc", "dem_pct_65", "zari_pct",
         "rm_RT_IF_pct_alto", "geotec_T3_pct", "arpsi_fluvial_km", "arpsi_costera_km"] + CRIT
        + [f"crit_climático_{k}" for k in CLIMAS] + [c for c in g if c.startswith(("fwi_", "pima_"))]
        + [f"rm_RT_{h}_pct_alto" for h in ["VOL", "SIS", "LAD", "IF", "INUF", "INUC"]] + [c for c in IND12 if c in g] + V24)
geo = g.to_crs(32628).geometry.simplify(8)
secs = []
for i, row in g.iterrows():
    gm = geo.iloc[i]
    polys = gm.geoms if gm.geom_type == "MultiPolygon" else [gm]
    rings = [[[round(x), round(y)] for x, y in p.exterior.coords] for p in polys]
    rec = {k: (None if pd.isna(row[k]) else (round(float(row[k]), 4) if k != "CUSEC" else row[k])) for k in cols}
    rec["anillos"] = rings
    secs.append(rec)
# infraestructuras OSM (si ya se ha ejecutado osm_infraestructuras.py en el Mac y el resultado esta en processed/)
infra = []
fo = sorted(OUT.glob(f"osm_infraestructuras_{ETQ}_v1_*.gpkg")) or sorted(OUT.glob("osm_infraestructuras_SC_LL_v1_*.gpkg"))
if fo:
    pt = gpd.read_file(fo[-1], layer="puntos").to_crs(32628)
    pt = pt[pt.CUSEC.notna() & (pt.categoria != "red_viaria")]
    idx = {c: i for i, c in enumerate(g.CUSEC)}
    infra = [[round(r.geometry.x), round(r.geometry.y), r.categoria, r.subtipo, r.nombre if isinstance(r.nombre, str) else "", idx[r.CUSEC]]
             for r in pt.itertuples() if r.CUSEC in idx]
    print(len(infra), "infraestructuras OSM en secciones")
# equipamientos oficiales (extraer_toshiba_tf.py): sustituyen a OSM en educacion y salud (OSM conserva farmacias y universidades)
ETAPA = {"infantil": "EEI CPEI", "ceip": "CEIP", "integrado": "CEO CPEIPS CPES", "ies": "IES",
         "fp": "CIFP CIPFP CPFP CPFPED IFPA IFPMP", "especial": "CEE CPEE", "adultos": "CEPA CEAD CAEPA"}
ETAPA = {e: k for k, v in ETAPA.items() for e in v.split()}
fr = sorted(OUT.glob("equip_sanidad_REGCESS_TF_v*.csv"))
fe = BASE / "datos/Centros_educativos_Canarias/raw/centros.csv"
if fr and fe.exists():
    pol = g[["CUSEC", "geometry"]].to_crs(32628)
    idx = {c: i for i, c in enumerate(g.CUSEC)}

    def a_secciones(df, lon, lat):
        p = gpd.GeoDataFrame(df.drop(columns=[c for c in df if c in ("CUSEC", "geometry", "index_right")]), geometry=gpd.points_from_xy(df[lon], df[lat]), crs=4326).to_crs(32628)
        j = gpd.sjoin(p, pol, predicate="within", how="inner")
        return j[~j.index.duplicated()]

    R = pd.read_csv(fr[-1]).dropna(subset=["lon", "lat"])
    cod = R["Tipo centro"].str.split(" ").str[0]
    R["sub"] = np.select([cod == "C231", cod == "C232", cod == "C2511", cod.str.startswith("C1")],
                         ["centro_salud", "consultorio", "salud_mental", "hospital"], "otro_sanitario")
    fh = sorted(OUT.glob("equip_hospitales_CNH_TF_v*.csv"))
    camas = dict(zip(pd.read_csv(fh[-1]).CCN, pd.read_csv(fh[-1]).CAMAS)) if fh else {}
    R["nom"] = [f"{n} ({int(camas[c])} camas)" if camas.get(c, 0) > 0 else n
                for n, c in zip(R["Nombre Centro"].str.title(), R["Código de Centro Normalizado REGCESS (CCN)"])]
    E = pd.read_csv(fe)
    E = E[(E.Isla == "TENERIFE") & (E.TipoCentro == "Docente")].dropna(subset=["Longitud", "Latitud"])
    E["sub"] = E.DesEtapaCentro.map(ETAPA).fillna("regimen_especial")
    E["nom"] = [d + n.title()[len(d):] if n.upper().startswith(d + " ") else n.title() for n, d in zip(E.Denominacion, E.DesEtapaCentro)]
    nuevo = []
    for df, cat, lon, lat in ((R, "salud", "lon", "lat"), (E, "educacion", "Longitud", "Latitud")):
        j = a_secciones(df, lon, lat)
        nuevo += [[round(r.geometry.x), round(r.geometry.y), cat, r.sub, r.nom, idx[r.CUSEC]] for r in j.itertuples()]
        print(f"{cat}: {len(j)} de {len(df)} centros oficiales en secciones")
    # OSM conserva farmacias y universidades (no estan en los registros extraidos)
    infra = [p for p in infra if p[2] not in ("salud", "educacion") or p[3] in ("pharmacy", "university")] + nuevo
    FUENTE_EQ = ("; equipamientos oficiales: REGCESS (Ministerio de Sanidad, 21-11-2026), Catalogo Nacional de "
                 "Hospitales 2025 y directorio de centros educativos del Gobierno de Canarias (21-11-2026)")
else:
    FUENTE_EQ = ""
# calor (calor_secciones.py): viviendas por clase de sol de tarde y de SVF, para recalcular con cualquier umbral
fcs = sorted(OUT.glob(f"calor_hist_{ETQ}_v*.json")) or sorted(OUT.glob("calor_hist_SC_LL_v*.json"))
if fcs:
    fc = fcs[-1]
    hc = json.load(open(fc))
    print("calor:", fc.name, len(hc), "secciones")
    for rec in secs:
        rec["calor"] = hc.get(rec["CUSEC"], [])
# cobertura de las capas que se calculan en el Mac por municipio (edificios, calor, infraestructuras OSM)
cob = {k: sorted({r["CUSEC"][:5] for r in secs if r.get("calor")}) if k == "calor" else sorted({secs[p[5]]["CUSEC"][:5] for p in infra}) for k in ("calor", "infra")}
json.dump({"ambito": ETQ, "municipios": {c: CORTO[c] for c in MUNIS}, "cobertura": cob,
           "secciones": secs, "infra": infra, "pgi_tenerife": pgi, "pobreza_base": POBREZA_BASE,
           "fuente": f"PENSARes gemelo {ETQ} v3 ({HOY}); PGI v32 20261129; exportacion v12 20261021; OpenStreetMap (ODbL), extracto Geofabrik 16-09-2026" + FUENTE_EQ},
          open(SALIDA, "w"), ensure_ascii=False, separators=(",", ":"))
print(SALIDA.name, SALIDA.stat().st_size // 1024, "KB")
# v17: el seccionado 2024 del INE parte 4 secciones; puente_pgi.py escribe las 595 del canonico. Despues de este script
# (y de preparar_3d_web.py, si se rehacen las escenas) hay que ejecutar scripts/secciones_nuevas_2024.py.
print("Recuerda: ejecuta ahora scripts/secciones_nuevas_2024.py (secciones nuevas del INE, seccionado 2024).")
