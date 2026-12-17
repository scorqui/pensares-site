"""Gemelo SC-LL v2: une la capa de peligros del gemelo (v1) con la vulnerabilidad de la exportacion v12 del corpus.

Entradas (copias del corpus en datos/corpus_copias/, carpeta Drive 1Stwgxds2dHwpaHd1Osyrnt0pqw8kkQ50):
  i04_multivulnerabilidad  criterios 0-1, compuesto geometrico y tipologia E/S/C (HIS y 2050 RCP8.5 = 58E)
  i08_idv                  Indice de Vulnerabilidad (IDV) absoluto y relativo
  i01_indicadores_criterio % de viviendas en riesgo RIESGOMAP >=3 por peligro (rie_pct_viv_*), renta, edad...
  d02_censo_anual          poblacion de 16+ (CEN_act_total_24) como peso de poblacion

Para no contar dos veces RIESGOMAP: la v12 ya lo mide por viviendas; el gemelo aporta peligros que la v12 no tiene
(ZARI, FWI futuro, PIMA 2050/2100, ARPSI, geotecnia). La exposicion a esos peligros se resume en
'peligros_nuevos_n' y la prioridad cruza vulnerabilidad alta (p75 del ambito) con algun peligro nuevo.

Salidas: processed/gemelo_SC_LL_v2_<AAAAMMDD>.{gpkg,parquet,csv}, resumen_prioridad_SC_LL_v2_<AAAAMMDD>.csv
"""
import datetime as dt
from pathlib import Path
import geopandas as gpd
import pandas as pd

BASE = Path(__file__).resolve().parents[1]
import sys; sys.path.insert(0, str(Path(__file__).parent))
from exportacion import RUTA as C   # v43: exportacion del corpus (v13.1)
OUT = BASE / "processed"
HOY = dt.date.today().strftime("%Y%m%d")
import sys; sys.path.insert(0, str(Path(__file__).parent))
from ambito import ETQ, CORTO
V1 = sorted(OUT.glob(f"riesgos_secciones_{ETQ}_v1_*.gpkg"))[-1]


def leer(nombre, cols):
    d = pd.read_csv(f"{C}{nombre}.csv", dtype={"CUSEC": str, "CUMUN": str})
    return d[["CUSEC"] + cols]


g = gpd.read_file(V1)
vul = (leer("i04_multivulnerabilidad", ["crit_socioeconómico", "crit_climático_HIS", "crit_riesgos", "crit_edificación",
                                        "crit_demográfico", "crit_accesibilidad", "n_criterios_alto_HIS", "n_criterios_alto_58E",
                                        "compuesto_geo_HIS", "compuesto_geo_58E", "tipologia_HIS", "tipologia_58E"])
       .merge(leer("i08_idv", ["IDV_A", "IDV_R"]), on="CUSEC")
       .merge(leer("i01_indicadores_criterio", ["eco_renta_mediana_uc", "dem_pct_65", "rie_pct_viv_incendio", "rie_pct_viv_ladera",
                                                "rie_pct_viv_inundacion", "rie_pct_viv_sismico", "rie_n_amenazas_media"]), on="CUSEC")
       .merge(leer("d02_censo_anual", ["CEN_act_total_24"]).rename(columns={"CEN_act_total_24": "pob16_2024"}), on="CUSEC"))
g = g.merge(vul, on="CUSEC", how="left")
assert g.compuesto_geo_HIS.notna().all(), "secciones sin vulnerabilidad v12"

# peligros que aporta el gemelo (umbrales provisionales, documentados en el diccionario)
nuevos = {
    "zari": g.zari_pct > 5,                                   # >5 % de la seccion en Zona de Alto Riesgo de Incendio
    # FWI medio 2070-2099 RCP8.5 > 20, solo donde hay combustible (ZARI o riesgo de incendio RIESGOMAP > 0):
    # en casco urbano el indice meteorologico no implica peligro de incendio forestal
    "fwi_futuro": (g.fwi_2070_2099_rcp85 > 20) & ((g.zari_pct > 0) | (g.rm_RT_IF_pct_alto > 0)),
    "costa_2050": g.pima_M14_NI_max.fillna(0) > 0,            # inundacion costera PIMA 2050 extremo TR100
    "arpsi": (g.arpsi_fluvial_km + g.arpsi_costera_km) > 0,
    "geotecnia_T3": g.geotec_T3_pct > 50,
}
for k, v in nuevos.items():
    g[f"pn_{k}"] = pd.Series(v, index=g.index).astype(int)
g["peligros_nuevos_n"] = g.filter(like="pn_").sum(axis=1)

# prioridad. La vulnerabilidad v12 (compuesto_geo_HIS) ya incluye RIESGOMAP en crit_riesgos, asi que el eje de
# peligro solo usa los peligros nuevos del gemelo, para no contar RIESGOMAP dos veces.
q75 = g.compuesto_geo_HIS.quantile(0.75)
g["vul_alta"] = (g.compuesto_geo_HIS >= q75).astype(int)
g["peligro_nuevo"] = (g.peligros_nuevos_n >= 1).astype(int)
g["cuadrante"] = g.vul_alta.map({1: "V+", 0: "V-"}) + g.peligro_nuevo.map({1: "P+", 0: "P-"})
g["prioridad"] = g.cuadrante.map({"V+P+": "1_muy_alta", "V+P-": "2_alta", "V-P+": "3_media", "V-P-": "4_baja"})

g.to_file(OUT / f"gemelo_{ETQ}_v2_{HOY}.gpkg", layer="secciones")
g.drop(columns="geometry").to_parquet(OUT / f"gemelo_{ETQ}_v2_{HOY}.parquet")
g.drop(columns="geometry").to_csv(OUT / f"gemelo_{ETQ}_v2_{HOY}.csv", index=False)

g["municipio"] = g.CUSEC.str[:5].map(CORTO)
res = (g.groupby(["municipio", "prioridad"]).agg(secciones=("CUSEC", "size"), pob16=("pob16_2024", "sum"))
       .reset_index())
res.to_csv(OUT / f"resumen_prioridad_{ETQ}_v2_{HOY}.csv", index=False)
print(res.to_string(index=False))
print(g[[c for c in g if c.startswith("pn_")]].sum().to_string())
print("umbral vulnerabilidad alta (p75 compuesto_geo_HIS):", round(q75, 3))
