"""Nombres legibles para las secciones censales del gemelo (para buscarlas y reconocerlas en el simulador).

Fuentes, ya en el corpus (no descarga nada):
  - EIEL 2017 (Diputación/Cabildo), capa NUCLEOS de cada municipio del ámbito (datos/EIEL_Canarias_2017_*): núcleo de población con más superficie en la sección.
  - simulador/datos.json, infraestructuras de OpenStreetMap con nombre (salud, educación, social, emergencias,
    transporte): referencias reconocibles dentro de la sección o, si no hay, la más cercana.

  - Opcional (argumento): extracto de OpenStreetMap (.osm.pbf de Geofabrik, el del corpus, u .osm): barrios
    (place=suburb, quarter, neighbourhood, village, hamlet) como puntos o áreas, y áreas residenciales con nombre
    (landuse=residential: urbanizaciones). Divide los núcleos urbanos de la EIEL en barrios.

Uso:
  python scripts/nombres_secciones.py                                   # solo EIEL + referencias
  python scripts/nombres_secciones.py ".../OSM_Canarias_viario/canary-islands-latest.osm.pbf"   # con barrios OSM
  python scripts/nombres_secciones.py processed/barrios_osm_TF_v1_<fecha>.gpkg   # reutiliza barrios ya extraídos
  GEMELO_AMBITO=CAN python scripts/nombres_secciones.py <pbf> --solo-barrios     # v22, Mac: solo el gpkg de barrios

Salidas:
  - simulador/nombres.json   {CUSEC: {zona, nucleo, barrio, ref, cerca, lug}}
  - processed/nombres_secciones_{ETQ}_v1_<fecha>.csv
  - con OSM: processed/barrios_osm_{ETQ}_v1_<fecha>.gpkg (capas puntos y areas, para revisar)

Regla del barrio: área OSM que cubre al menos un 25 % de la sección (la de más cobertura; a igualdad, la de rango
mayor: suburb > quarter > neighbourhood > village > hamlet > urbanización); si no hay, el punto de barrio dentro de
la sección de rango mayor (y el más central); si tampoco, el punto de barrio más cercano al centro de la
sección a menos de 600 m (se marca «cerca de»).
En los núcleos urbanos de la EIEL el barrio pasa a ser la zona; fuera de ellos se añade («Taco – San Matías»).
"""
import json, re, sys, zipfile, tempfile, datetime
from pathlib import Path
import geopandas as gpd, pandas as pd
from shapely.geometry import Point

R = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ambito import ETQ, AMBITOS  # noqa: E402
FECHA = datetime.date.today().strftime('%Y%m%d')
MIN = {'de', 'del', 'la', 'las', 'los', 'el', 'y', 'e', 'a'}


def sinac(s):
    import unicodedata
    return ''.join(ch for ch in unicodedata.normalize('NFD', s.lower()) if unicodedata.category(ch) != 'Mn')


def titulo(n):
    n = n.strip().strip('*').strip()
    if n.endswith('(NUCLEO)'):
        base = n[:-8].strip()
        return {'SANTA CRUZ DE TENERIFE': 'Santa Cruz (núcleo urbano)', 'LA LAGUNA': 'La Laguna (núcleo urbano)'}.get(base, titulo(base))
    m = re.match(r'^(.*) \((LA|LAS|LOS|EL)\)$', n) or re.match(r'^(.*), ?(LA|LAS|LOS|EL)$', n)   # "CUESTA (LA)", "ISLETA, LA"
    if m:
        n = m.group(2) + ' ' + m.group(1)
    w = n.lower().split()
    t = ' '.join(x if (i and x in MIN) else x[:1].upper() + x[1:] for i, x in enumerate(w))
    return re.sub(r'([-/(])(\w)', lambda m: m.group(1) + m.group(2).upper(), t)


ABR = [(r'Colegio de Educaci[oó]n Infantil y Primaria', 'CEIP'), (r'Centro de Educaci[oó]n Infantil y Primaria', 'CEIP'),
       (r'Instituto de Educaci[oó]n Secundaria', 'IES'), (r'Centro de Educaci[oó]n Obligatoria', 'CEO'),
       (r'Escuela Universitaria', 'E. U.'), (r'Universidad de La Laguna', 'ULL')]


def corto(n):
    for a, b in ABR:
        n = re.sub(a, b, n, flags=re.I)
    return n.replace('"', '').strip()


def peso(p):
    """Cuanto menor, mejor referencia para reconocer el lugar."""
    cat, sub, nom = p[2], p[3], p[4] or ''
    l = nom.lower()
    if re.search(r'\b(lcd[ao]|ldo|dr\.?|dra\.?)\b', l) or (sub in ('pharmacy', 'doctors') and not re.search(r'farmacia|cl[ií]nica|centro', l)):
        return 9                                         # nombres de personas: poco útiles
    if re.search(r'dental|odontol|fisioterap|est[eé]tica|veterinari|coliving|hostel|clinica privada|psicolog|[oó]ptica|podolog', l):
        return 9                                         # comercios sanitarios: poco reconocibles
    if re.search(r'hospital|centro de salud|consultorio', l): return 0
    if re.search(r'ceip|c\.e\.i\.p|colegio|ies\b|instituto de educaci|escuela infantil', l): return 1
    if re.search(r'centro ciudadano|asociaci[oó]n de vecinos|centro cultural|polideportivo|biblioteca', l): return 2
    if cat in ('salud', 'educacion', 'social'): return 3
    if cat in ('emergencias', 'transporte'): return 4
    return 8


RANGO = {'suburb': 0, 'quarter': 1, 'neighbourhood': 2, 'village': 3, 'hamlet': 4, 'residential': 5}


def lugares_osm(ruta, ambito):
    """Puntos y áreas de barrio de un extracto OSM, recortados al ámbito (EPSG:32628)."""
    import osmium
    from shapely import wkb

    class L(osmium.SimpleHandler):
        def __init__(s):
            super().__init__()
            s.f, s.p, s.a = osmium.geom.WKBFactory(), [], []

        def _tipo(s, t):
            pl = t.get('place')
            if pl in RANGO:
                return pl
            if t.get('landuse') == 'residential':
                return 'residential'
            return None

        def node(s, n):
            t = s._tipo(n.tags)
            if t and t != 'residential' and n.tags.get('name'):
                s.p.append(dict(nombre=n.tags['name'], tipo=t, osm_id=n.id, geometry=wkb.loads(s.f.create_point(n), hex=True)))

        def area(s, a):
            t = s._tipo(a.tags)
            if t and a.tags.get('name'):
                try:
                    s.a.append(dict(nombre=a.tags['name'], tipo=t, osm_id=a.orig_id(),
                                    geometry=wkb.loads(s.f.create_multipolygon(a), hex=True)))
                except Exception:
                    pass

    h = L()
    h.apply_file(str(ruta), locations=True, idx='flex_mem')
    P = gpd.GeoDataFrame(h.p, geometry='geometry', crs=4326).to_crs(32628) if h.p else gpd.GeoDataFrame(columns=['nombre', 'tipo', 'osm_id', 'geometry'], geometry='geometry', crs=32628)
    A = gpd.GeoDataFrame(h.a, geometry='geometry', crs=4326).to_crs(32628) if h.a else gpd.GeoDataFrame(columns=['nombre', 'tipo', 'osm_id', 'geometry'], geometry='geometry', crs=32628)
    P = P[P.intersects(ambito)].reset_index(drop=True)
    A = A[A.intersects(ambito)].reset_index(drop=True)
    return P, A


def barrios(G, P, A):
    """Barrio de cada sección: {CUSEC: (nombre, cerca, [todos los nombres que tocan la sección])}."""
    out = {}
    for c, geo in G.geometry.items():
        sa, todos, best = geo.area, [], None
        if len(A):
            for _, r in A[A.intersects(geo)].iterrows():
                cov = r.geometry.intersection(geo).area / sa
                if cov > 0.02:
                    todos.append(r.nombre)
                # urbanización (residential) solo si cubre casi toda la sección
                if cov >= (0.25 if r.tipo != 'residential' else 0.5):
                    k = (round(cov, 1), -RANGO[r.tipo])
                    if best is None or k > best[0]:
                        best = (k, r.nombre)
        nom, cerca = (best[1], False) if best else (None, False)
        if len(P):
            dentro = P[P.within(geo)]
            todos += list(dentro.nombre)
            if nom is None and len(dentro):
                ce = geo.representative_point()
                d = dentro.assign(r=dentro.tipo.map(RANGO), d=dentro.distance(ce)).sort_values(['r', 'd'])
                nom = d.nombre.iloc[0]
            if nom is None:                                   # como un Voronoi: el barrio más cercano al centro
                dd = P[P.tipo != 'hamlet'].distance(geo.representative_point())
                if len(dd) and dd.min() < 600:
                    nom, cerca = P.nombre[dd.idxmin()], True
        out[c] = (nom, cerca, list(dict.fromkeys(todos)))
    return out


def main():
    d = json.load(open(R / 'simulador/datos.json', encoding='utf-8'))
    S, I = d['secciones'], d.get('infra', [])
    G = gpd.read_parquet(R / 'datos/corpus_copias/geom_secciones.parquet')
    G = G[G.CUSEC.isin({s['CUSEC'] for s in S})].to_crs(32628).set_index('CUSEC')
    if '--solo-barrios' in sys.argv:      # v22 (Mac): solo extrae los barrios de OSM; los nombres se rehacen en la nube
        P, A = lugares_osm(sys.argv[1], G.union_all().buffer(500))
        gp = R / f'processed/barrios_osm_{ETQ}_v1_{FECHA}.gpkg'
        if len(P): P.to_file(gp, layer='puntos')
        if len(A): A.to_file(gp, layer='areas')
        print(f'OSM: {len(P)} puntos de barrio y {len(A)} áreas con nombre -> {gp.name}')
        return
    N = []
    # v21: EIEL de todas las islas (Tenerife 2017; el resto, el año más reciente: descargar_eiel_islas.py)
    zips = {z.stem[-5:]: z for z in sorted(R.glob('datos/EIEL_Canarias_*/raw/EIEL_*.zip'))}
    for m in sorted({s['CUSEC'][:5] for s in S}):
        if m not in zips:
            print('sin EIEL:', m)
            continue
        t = tempfile.mkdtemp()
        zipfile.ZipFile(zips[m]).extractall(t)
        N.append(gpd.read_file(Path(t) / 'NUCLEOS.shp'))
    N = pd.concat(N).to_crs(32628)
    N = N[N.geometry.notna() & ~N.geometry.is_empty]
    # Fuerteventura (EIEL 2012) marca «(N)» núcleo y «(D)» diseminado
    dfv = N.nombre.str.contains(r'\(D\)\s*$', regex=True)
    N.loc[dfv, 'nombre'] = 'DISEMINADO DE ' + N.loc[dfv, 'nombre'].str.replace(r'\s*\(D\)\s*$', '', regex=True)
    N['nombre'] = N.nombre.str.replace(r'\s*\(N\)\s*$', '', regex=True)
    # «*DISEMINADO*» -> «Diseminado de <entidad>» (la entidad singular se nombra por su primer núcleo)
    dis = N.nombre.str.upper().str.contains('DISEMINADO')
    ent = N[~dis].sort_values('codigo_ine').groupby(['municipio', 'ident_sing']).nombre.first()
    N.loc[dis, 'nombre'] = [f"DISEMINADO DE {ent.get((m, e), '').replace(' (NUCLEO)', '')}".strip().removesuffix(' DE')
                            for m, e in zip(N.loc[dis, 'municipio'], N.loc[dis, 'ident_sing'])]
    x = gpd.overlay(G.reset_index()[['CUSEC', 'geometry']], N[['nombre', 'geometry']], how='intersection')
    x['a'] = x.area
    x = x.sort_values('a', ascending=False)
    nuc = {c: [titulo(n) for n, a in zip(g.nombre, g.a) if a > 2000] or [titulo(g.nombre.iloc[0])] for c, g in x.groupby('CUSEC')}
    # zona: el núcleo con más superficie; si otro ocupa al menos un tercio de esa superficie, se nombran los dos
    zona = {}
    for c, g in x.groupby('CUSEC'):
        np_ = g.nombre.str.upper().str.contains('DISEMINADO|CORONA FORESTAL|^\\*', regex=True)   # sin núcleo poblado
        g = g[~np_] if (~np_).any() else g
        g = g[g.a > 0.15 * g.a.max()]                     # descarta roces de borde
        n = list(dict.fromkeys(titulo(v) for v in g.nombre))
        if len(n) >= 4:                                   # secciones rurales con muchos caseríos (Anaga)
            zona[c] = f'{n[0]}, {n[1]} y {len(n) - 2} núcleos más'
        else:
            zona[c] = n[0] + (f' y {n[1]}' if len(n) > 1 and g.a.iloc[1] > g.a.iloc[0] / 3 else '')

    BAR = {}
    if len(sys.argv) > 1 and sys.argv[1].endswith('.gpkg'):     # barrios ya extraídos en otra ejecución
        import pyogrio
        capas = [c[0] for c in pyogrio.list_layers(sys.argv[1])]
        vacio = gpd.GeoDataFrame(geometry=[], crs=32628)
        P = gpd.read_file(sys.argv[1], layer='puntos') if 'puntos' in capas else vacio
        A = gpd.read_file(sys.argv[1], layer='areas') if 'areas' in capas else vacio
        print(f'Barrios de {Path(sys.argv[1]).name}: {len(P)} puntos y {len(A)} áreas')
        BAR = barrios(G, P.to_crs(32628), A.to_crs(32628))
    elif len(sys.argv) > 1:
        P, A = lugares_osm(sys.argv[1], G.union_all().buffer(500))
        print(f'OSM: {len(P)} puntos de barrio y {len(A)} áreas con nombre en el ámbito')
        gp = R / f'processed/barrios_osm_{ETQ}_v1_{FECHA}.gpkg'
        if len(P): P.to_file(gp, layer='puntos')
        if len(A): A.to_file(gp, layer='areas')
        BAR = barrios(G, P, A)

    pts = [p for p in I if p[4] and p[2] in ('salud', 'educacion', 'social', 'emergencias', 'transporte')]
    out, filas = {}, []
    viejo = json.load(open(R / 'simulador/nombres.json', encoding='utf-8')) if (R / 'simulador/nombres.json').exists() else {}
    for i, s in enumerate(S):
        c = s['CUSEC']
        # secciones del seccionado 2024 (secciones_nuevas_2024.py) y, en el ámbito CAN, las de Tenerife (v21: sus
        # referencias ya se retocaron a mano en otras versiones): conservan su nombre
        if c not in G.index or (ETQ == 'CAN' and c[:5] in AMBITOS['TF'] and c in viejo):
            if c in viejo:
                out[c] = viejo[c]
            continue
        dentro = sorted([p for p in pts if p[5] == i], key=lambda p: (peso(p), len(p[4])))
        ref, cerca = None, False
        buenos = [p for p in dentro if peso(p) < 9]
        if buenos:
            ref = corto(buenos[0][4])
        else:
            ce = G.loc[c].geometry.representative_point()
            cand = sorted((p for p in pts if peso(p) <= 3), key=lambda p: ce.distance(Point(p[0], p[1])))
            if cand and ce.distance(Point(cand[0][0], cand[0][1])) < 700:
                ref, cerca = corto(cand[0][4]), True
        nucleo = zona.get(c, '')
        bar, bcerca, btodos = BAR.get(c, (None, False, []))
        if bar and '(núcleo urbano)' in nucleo:
            z = ('cerca de ' if bcerca else '') + bar
        elif bar and not bcerca and sinac(nucleo) and (sinac(nucleo) in sinac(bar) or
                                                      set(w for w in sinac(nucleo).split() if len(w) > 3) <= set(sinac(bar).split())):
            z = bar                                       # el barrio ya contiene el núcleo («San Juan de los Perales»)
        elif bar and not bcerca and sinac(bar) not in sinac(nucleo) and 'núcleos más' not in nucleo:
            z = f'{nucleo} – {bar}'                       # (con muchos núcleos, un caserío más no aclara)
        else:
            z = nucleo
        lug = list(dict.fromkeys(btodos + nuc.get(c, []) + [corto(p[4]) for p in dentro]))
        out[c] = {'zona': z, 'nucleo': nucleo, 'barrio': bar, 'ref': ref, 'cerca': cerca, 'lug': lug}
        filas.append({'CUSEC': c, 'zona': z, 'nucleo_EIEL': nucleo, 'barrio_OSM': bar or '', 'barrio_cercano': bcerca,
                      'referencia': ref or '', 'referencia_cercana': cerca, 'n_lugares_con_nombre': len(dentro)})
    json.dump(out, open(R / 'simulador/nombres.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    df = pd.DataFrame(filas)
    df.to_csv(R / f'processed/nombres_secciones_{ETQ}_v1_{FECHA}.csv', index=False)
    print(f'{len(out)} secciones; con referencia dentro {int((df.referencia != "").sum() - df.referencia_cercana.sum())}, '
          f'cercana {int(df.referencia_cercana.sum())}, sin referencia {int((df.referencia == "").sum())}')
    if BAR:
        print(f'barrio OSM: {int((df.barrio_OSM != "").sum())} secciones ({int(df.barrio_cercano.sum())} por cercanía); '
              f'núcleo urbano sin barrio: {int(df.zona.str.contains("núcleo urbano").sum())}')
    print(df.zona.value_counts().head(8).to_string())


if __name__ == '__main__':
    main()
