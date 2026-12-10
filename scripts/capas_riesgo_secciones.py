"""Gemelo digital (ámbito en scripts/ambito.py: TF = toda Tenerife, SC_LL = Santa Cruz y La Laguna). Paso 1: capas de peligro y riesgo por seccion censal.

Entradas (datos/*/raw, sin modificar) y geometria de secciones del corpus (datos/corpus_copias/geom_secciones.parquet,
copia de 10_DATOS/.../geom_secciones.parquet, EPSG:4083 = REGCAN95 UTM 28N, practicamente igual a EPSG:32628).

Salidas en processed/:
  - riesgos_secciones_{ETQ}_v1_<fecha>.gpkg / .parquet / .csv  (una fila por seccion, clave CUSEC)
  - capas_{ETQ}_v1_<fecha>.gpkg  (capas vectoriales recortadas al ambito)
  - raster/RIESGOMAP_<tipo>_<peligro>_{ETQ}.tif  (recortes de RIESGOMAP)
  - diccionario_riesgos_secciones_v1_<fecha>.csv
"""
import datetime as dt, glob, zipfile, tempfile
from pathlib import Path
import numpy as np, pandas as pd, geopandas as gpd, rasterio, xarray as xr
from rasterio.mask import mask

BASE = Path(__file__).resolve().parents[1]
D, OUT = BASE / "datos", BASE / "processed"
(OUT / "raster").mkdir(parents=True, exist_ok=True)
HOY = dt.date.today().strftime("%Y%m%d")
import sys; sys.path.insert(0, str(Path(__file__).parent))
from ambito import ETQ, MUNIS   # GEMELO_AMBITO=SC_LL o TF (por defecto)
CRS = 32628
TMP = Path(tempfile.mkdtemp())

def descomprimir(z):
    dest = TMP / Path(z).stem
    zipfile.ZipFile(z).extractall(dest)
    return dest

# --- 1. Ambito: secciones del corpus -------------------------------------------------------------------------
sec = gpd.read_parquet(D / "corpus_copias/geom_secciones.parquet")
sec = sec[sec.CUSEC.str[:5].isin(MUNIS)].to_crs(CRS).reset_index(drop=True)
sec["cod_municipio"] = sec.CUSEC.str[:5]
sec["area_km2"] = sec.area / 1e6
ambito = sec.dissolve().geometry.iloc[0]
print(f"{len(sec)} secciones ({sec.cod_municipio.value_counts().to_dict()})")
dicc = [("CUSEC", "Seccion censal INE (seccionado canonico del corpus)", "corpus PENSARes"),
        ("cod_municipio", "Codigo INE del municipio", "corpus"), ("area_km2", "Superficie de la seccion", "calculado")]

# --- 2. RIESGOMAP: riesgo economico (RE), social (RS) y total (RT) para seis peligros --------------------------
PELIGROS = {"VOL": "volcanico", "SIS": "sismico", "LAD": "movimientos de ladera", "IF": "incendio forestal",
            "INUF": "inundacion fluvial", "INUC": "inundacion costera"}
TIPOS = {"RT": "riesgo total", "RS": "riesgo social", "RE": "riesgo economico"}
rm = descomprimir(D / "RIESGOMAP_memorias_cartografia/raw/gobcan_riesgomap_cartografia.zip")
for t in TIPOS:
    for p in PELIGROS:
        with rasterio.open(rm / f"{t}_{p}.tif") as r:
            nd = 255 if p == "LAD" else None
            # recorte del ambito (para el visor)
            arr, tr = mask(r, [ambito], crop=True, nodata=0 if nd is None else 255)
            meta = r.meta | dict(height=arr.shape[1], width=arr.shape[2], transform=tr, crs=f"EPSG:{CRS}",
                                 compress="deflate", nodata=nd if nd is not None else 0, driver="GTiff")
            with rasterio.open(OUT / "raster" / f"RIESGOMAP_{t}_{p}_{ETQ}.tif", "w", **meta) as w:
                w.write(arr)
            # estadisticos por seccion
            alto, medio = [], []
            for g in sec.geometry:
                a, _ = mask(r, [g], crop=True, filled=False)
                v = a.compressed()
                v = v[v != 255]
                n = v.size
                alto.append(np.nan if n == 0 else 100 * (v >= 4).sum() / n)
                medio.append(np.nan if n == 0 else (v[v > 0].mean() if (v > 0).any() else 0))
        c1, c2 = f"rm_{t}_{p}_pct_alto", f"rm_{t}_{p}_clase_media"
        sec[c1], sec[c2] = alto, medio
        dicc += [(c1, f"RIESGOMAP {TIPOS[t]} {PELIGROS[p]}: % de la superficie en clase alta o muy alta (4-5)", "RIESGOMAP 2014"),
                 (c2, f"RIESGOMAP {TIPOS[t]} {PELIGROS[p]}: clase media (1 muy bajo - 5 muy alto) sobre la superficie con riesgo", "RIESGOMAP 2014")]
    print("RIESGOMAP", t, "hecho")

# indice simple de multiexposicion: numero de peligros con riesgo total alto en mas del UMBRAL_MP % de la seccion.
# v30: umbral calibrado en el 2 % (antes 10 %, provisional) con scripts/calibrar_multipeligro.py: es el que mejor
# coincide con el % de viviendas en peligro alto de Catastro (kappa media 0,47 frente a 0,33 con el 10 %).
UMBRAL_MP = 2
cols = [f"rm_RT_{p}_pct_alto" for p in PELIGROS]
sec["multipeligro_n"] = (sec[cols] > UMBRAL_MP).sum(axis=1)
sec["multipeligro_lista"] = sec[cols].apply(lambda r: ";".join(PELIGROS[c.split("_")[2]] for c in cols if r[c] > UMBRAL_MP), axis=1)
dicc += [("multipeligro_n", f"Numero de peligros (de 6) con riesgo total alto/muy alto en >{UMBRAL_MP} % de la seccion", "calculado [umbral calibrado v30]"),
         ("multipeligro_lista", "Peligros que cumplen la condicion anterior", "calculado")]

# --- 3. Incendios: ZARI y peligro meteorologico (FWI, GOTA-ULL) ---------------------------------------------------
z = descomprimir(D / "ZARI_incendios/raw/ZARI.zip")
zari = gpd.read_file(next(z.rglob("*.shp")))
if zari.crs is None:            # el shp no trae .prj; coordenadas UTM 28N (comprobado con la extension)
    zari = zari.set_crs(CRS)
zari = zari.to_crs(CRS)
inter = gpd.overlay(sec[["CUSEC", "geometry"]], zari[["ZONA", "geometry"]], how="intersection")
pct = (inter.dissolve("CUSEC").area / sec.set_index("CUSEC").area * 100).rename("zari_pct")
sec = sec.merge(pct, left_on="CUSEC", right_index=True, how="left").fillna({"zari_pct": 0})
dicc.append(("zari_pct", "% de la seccion dentro de una Zona de Alto Riesgo de Incendio forestal (ZARI)", "Gobierno de Canarias"))

cent = sec.geometry.centroid.to_crs(4326)
lon, lat = xr.DataArray(cent.x.values, dims="s"), xr.DataArray(cent.y.values, dims="s")
fwi_dir = D / "FWI_proyecciones_GOTA_ULL/raw"
for var, pat in [("fwi", "monthly_mean"), ("fot30", "year_mean"), ("lofs", "year_mean")]:
    periodos = sorted({"_".join(Path(f).name.split("_")[2:5]).replace(f"_{pat.split('_')[0]}", "")
                       for f in glob.glob(str(fwi_dir / f"canary_{var}_*"))})
    for per in periodos:
        fs = sorted(glob.glob(str(fwi_dir / f"canary_{var}_{per}_*")))
        vals = []
        for f in fs:
            da = xr.open_dataset(f)[var].mean("time")
            vals.append(da.sel(longitude=lon, latitude=lat, method="nearest").values)
        c = f"{var}_{per}"
        sec[c] = np.nanmean(vals, axis=0)
        dicc.append((c, f"{var.upper()} ({'media anual de las medias mensuales' if var=='fwi' else 'media anual'}), periodo/escenario {per}, media de {len(fs)} GCM con WRF-ULL; celda mas cercana al centroide", "GOTA-ULL, Sci Rep 2022 (CC BY 4.0)"))
print("incendios hecho")

# --- 4. Costa: PIMA Adapta (indice de riesgo por celda) e infraestructuras costeras ---------------------------------
pz = descomprimir(D / "PIMA_Adapta_Costas_Canarias/raw/indices_riesgos_gpkg.zip")
pima = gpd.read_file(next(pz.rglob("*.gpkg")), layer="Sintesis").to_crs(CRS)
pima = pima[pima.CODMUN.astype(str).isin(MUNIS)]
ESC = {"M09": "2050 escenario medio TR100", "M14": "2050 escenario extremo TR100",
       "M19": "2100 escenario medio TR100", "M24": "2100 escenario extremo TR100"}
j = gpd.sjoin(pima[[f"{m}N_I" for m in ESC] + ["geometry"]], sec[["CUSEC", "geometry"]], predicate="intersects")
agg = j.groupby("CUSEC")[[f"{m}N_I" for m in ESC]].max()
agg.columns = [f"pima_{m}_NI_max" for m in ESC]
sec = sec.merge(agg, left_on="CUSEC", right_index=True, how="left")
dicc += [(f"pima_{m}_NI_max", f"PIMA Adapta Costas: valor maximo de N_I en las celdas que tocan la seccion, {d} [VERIFICAR definicion de N_I en el informe]", "PIMA Adapta Costas Canarias (SITCAN/MITECO)") for m, d in ESC.items()]

# --- 5. Inundacion fluvial: tramos ARPSI del PEINCA ---------------------------------------------------------------
arpsi = gpd.read_file(D / "PEINCA_ARPSI/raw/arpsi.gpkg").to_crs(CRS)
# overlay no cruza lineas con poligonos: se empareja con sjoin y se mide la interseccion de cada par
ja = gpd.sjoin(arpsi[["arpsi_codigo", "arpsi_tipo", "geometry"]], sec[["CUSEC", "geometry"]], predicate="intersects")
ja["km"] = [g.intersection(sec.geometry.iloc[i]).length / 1000 for g, i in zip(ja.geometry, ja.index_right)]
for tipo in ("Fluvial", "Costera"):
    t = tipo.lower()
    la = ja[ja.arpsi_tipo == tipo].groupby("CUSEC").agg(**{f"arpsi_{t}_km": ("km", "sum"), f"arpsi_{t}_n": ("arpsi_codigo", "nunique")})
    sec = sec.merge(la, left_on="CUSEC", right_index=True, how="left").fillna({f"arpsi_{t}_km": 0, f"arpsi_{t}_n": 0})
    dicc += [(f"arpsi_{t}_km", f"Km de tramos ARPSI de tipo {t} (PEINCA) dentro de la seccion", "PEINCA, Gobierno de Canarias"),
             (f"arpsi_{t}_n", f"Numero de ARPSI {t}s distintas que cruzan la seccion", "PEINCA")]

# --- 6. Terreno: Mapa Geotecnico (grupos de terreno del CTE) -------------------------------------------------------
gz = descomprimir(D / "Mapa_Geotecnico_Canarias/raw/gobcan_mapa-geotecnico_spatialite.zip")
gt = gpd.read_file(next(gz.rglob("*.sqlite")), layer="grupos_terreno_cte").to_crs(CRS)
gt = gt[gt.intersects(ambito)]
og = gpd.overlay(sec[["CUSEC", "geometry"]], gt[["grupo", "geometry"]], how="intersection")
og["a"] = og.area
t3 = og[og.grupo.str.startswith("T3")].groupby("CUSEC").a.sum() / sec.set_index("CUSEC").area * 100
sec = sec.merge(t3.rename("geotec_T3_pct"), left_on="CUSEC", right_index=True, how="left").fillna({"geotec_T3_pct": 0})
dicc.append(("geotec_T3_pct", "% de la seccion en terreno desfavorable (grupo T3 del CTE)", "Mapa Geotecnico de Canarias"))

# --- 7. Guardar ------------------------------------------------------------------------------------------------
sec["municipio"] = sec.cod_municipio.map(MUNIS)
num = sec.select_dtypes("number").columns
sec[num] = sec[num].round(3)
sec.to_file(OUT / f"riesgos_secciones_{ETQ}_v1_{HOY}.gpkg", layer="secciones", driver="GPKG")
sec.to_parquet(OUT / f"riesgos_secciones_{ETQ}_v1_{HOY}.parquet")
sec.drop(columns="geometry").to_csv(OUT / f"riesgos_secciones_{ETQ}_v1_{HOY}.csv", index=False)
pd.DataFrame(dicc, columns=["columna", "descripcion", "fuente"]).to_csv(OUT / f"diccionario_riesgos_secciones_v1_{HOY}.csv", index=False)

capas = OUT / f"capas_{ETQ}_v1_{HOY}.gpkg"
gpd.GeoDataFrame({"ambito": [ETQ]}, geometry=[ambito], crs=CRS).to_file(capas, layer="ambito")
gpd.clip(zari, ambito).to_file(capas, layer="zari_incendios")
gpd.clip(arpsi, ambito).to_file(capas, layer="peinca_arpsi")
pima.to_file(capas, layer="pima_costas_celdas")
inf = gpd.read_file(next(descomprimir(D / "PIMA_Adapta_Costas_Canarias/raw/infraestructuras_gpkg.zip").rglob("*.gpkg"))).to_crs(CRS)
gpd.clip(inf, ambito.buffer(500)).to_file(capas, layer="pima_infraestructuras_costeras")
gpd.clip(gt, ambito).to_file(capas, layer="geotecnico_grupos_cte")
for z in sorted(glob.glob(str(D / "EIEL_Canarias_2017_*/raw/*.zip"))):
    e = descomprimir(z)
    for lay in ("NUCLEOS", "MUNICIPIOS"):
        g = gpd.read_file(next(e.rglob(f"{lay}.shp")))
        g = (g.set_crs(CRS) if g.crs is None else g).to_crs(CRS)
        g["fichero_origen"] = Path(z).name
        g.to_file(capas, layer=f"eiel2017_{lay.lower()}", mode="a" if (capas.exists() and f"eiel2017_{lay.lower()}" in [l[0] for l in __import__('pyogrio').list_layers(capas)]) else "w")
print("Hecho:", OUT)
