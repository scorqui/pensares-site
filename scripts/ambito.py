"""Ámbito del gemelo: qué municipios entran y con qué etiqueta se nombran las salidas.

Se elige con la variable de entorno GEMELO_AMBITO (por defecto TF, toda Tenerife):
    GEMELO_AMBITO=SC_LL python scripts/capas_riesgo_secciones.py     # el ámbito original (Santa Cruz y La Laguna)
    python scripts/capas_riesgo_secciones.py                         # toda Tenerife (31 municipios, 595 secciones)

Las salidas llevan la etiqueta del ámbito (riesgos_secciones_TF_v1_..., gemelo_TF_v2_...). Las del ámbito SC_LL
anteriores se conservan con su nombre.
"""
import os

AMBITOS = {
    "SC_LL": ["38038", "38023"],
    "TF": ["38001", "38004", "38005", "38006", "38010", "38011", "38012", "38015", "38017", "38018", "38019", "38020",
           "38022", "38023", "38025", "38026", "38028", "38031", "38032", "38034", "38035", "38038", "38039", "38040",
           "38041", "38042", "38043", "38044", "38046", "38051", "38052"],
}
NOMBRES = {
    "38001": "Adeje", "38004": "Arafo", "38005": "Arico", "38006": "Arona", "38010": "Buenavista del Norte",
    "38011": "Candelaria", "38012": "Fasnia", "38015": "Garachico", "38017": "Granadilla de Abona", "38018": "La Guancha",
    "38019": "Guía de Isora", "38020": "Güímar", "38022": "Icod de los Vinos", "38023": "San Cristóbal de La Laguna",
    "38025": "La Matanza de Acentejo", "38026": "La Orotava", "38028": "Puerto de la Cruz", "38031": "Los Realejos",
    "38032": "El Rosario", "38034": "San Juan de la Rambla", "38035": "San Miguel de Abona",
    "38038": "Santa Cruz de Tenerife", "38039": "Santa Úrsula", "38040": "Santiago del Teide", "38041": "El Sauzal",
    "38042": "Los Silos", "38043": "Tacoronte", "38044": "El Tanque", "38046": "Tegueste",
    "38051": "La Victoria de Acentejo", "38052": "Vilaflor de Chasna",
}
# nombre corto para tablas y leyendas
CORTO = dict(NOMBRES, **{"38023": "La Laguna", "38038": "Santa Cruz", "38017": "Granadilla", "38035": "San Miguel",
                         "38025": "La Matanza", "38051": "La Victoria", "38052": "Vilaflor", "38010": "Buenavista",
                         "38034": "S. Juan de la Rambla"})
# códigos de Catastro cuando difieren del INE (en los nombres de fichero de ANALISIS_8ISLAS)
CATASTRO = {"38038": "38900"}

# v21: toda Canarias (88 municipios, 1.388 secciones). La Graciosa (1 seccion de Teguise) se cuenta con Lanzarote.
ISLAS = {  # isla -> municipios (codigo INE)
    "Tenerife": AMBITOS["TF"],
    "Gran Canaria": ["35001", "35002", "35005", "35006", "35008", "35009", "35011", "35012", "35013", "35016", "35019",
                     "35020", "35021", "35022", "35023", "35025", "35026", "35027", "35031", "35032", "35033"],
    "Lanzarote": ["35004", "35010", "35018", "35024", "35028", "35029", "35034"],
    "Fuerteventura": ["35003", "35007", "35014", "35015", "35017", "35030"],
    "La Palma": ["38007", "38008", "38009", "38014", "38016", "38024", "38027", "38029", "38030", "38033", "38037",
                 "38045", "38047", "38053"],
    "La Gomera": ["38002", "38003", "38021", "38036", "38049", "38050"],
    "El Hierro": ["38013", "38048", "38901"],
}
ISLA_DE = {m: i for i, ms in ISLAS.items() for m in ms}
NOMBRES.update({
    "35001": "Agaete", "35002": "Agüimes", "35005": "Artenara", "35006": "Arucas", "35008": "Firgas", "35009": "Gáldar",
    "35011": "Ingenio", "35012": "Mogán", "35013": "Moya", "35016": "Las Palmas de Gran Canaria",
    "35019": "San Bartolomé de Tirajana", "35020": "La Aldea de San Nicolás", "35021": "Santa Brígida",
    "35022": "Santa Lucía de Tirajana", "35023": "Santa María de Guía de Gran Canaria", "35025": "Tejeda", "35026": "Telde",
    "35027": "Teror", "35031": "Valsequillo de Gran Canaria", "35032": "Valleseco", "35033": "Vega de San Mateo",
    "35004": "Arrecife", "35010": "Haría", "35018": "San Bartolomé", "35024": "Teguise", "35028": "Tías", "35029": "Tinajo",
    "35034": "Yaiza", "35003": "Antigua", "35007": "Betancuria", "35014": "La Oliva", "35015": "Pájara",
    "35017": "Puerto del Rosario", "35030": "Tuineje", "38007": "Barlovento", "38008": "Breña Alta", "38009": "Breña Baja",
    "38014": "Fuencaliente de La Palma", "38016": "Garafía", "38024": "Los Llanos de Aridane", "38027": "El Paso",
    "38029": "Puntagorda", "38030": "Puntallana", "38033": "San Andrés y Sauces", "38037": "Santa Cruz de La Palma",
    "38045": "Tazacorte", "38047": "Tijarafe", "38053": "Villa de Mazo", "38002": "Agulo", "38003": "Alajeró",
    "38021": "Hermigua", "38036": "San Sebastián de La Gomera", "38049": "Valle Gran Rey", "38050": "Vallehermoso",
    "38013": "Frontera", "38048": "Valverde", "38901": "El Pinar de El Hierro"})
CORTO.update({c: NOMBRES[c] for c in NOMBRES if c not in CORTO})
CORTO.update({"35016": "Las Palmas de G. C.", "35019": "S. Bartolomé de Tirajana", "35022": "Santa Lucía",
              "35023": "Guía (G. C.)", "35031": "Valsequillo", "35033": "San Mateo", "35020": "La Aldea",
              "38014": "Fuencaliente", "38024": "Los Llanos", "38036": "San Sebastián", "38037": "S. C. de La Palma",
              "38901": "El Pinar", "38053": "Mazo"})
AMBITOS["CAN"] = [m for ms in ISLAS.values() for m in ms]

ETQ = os.environ.get("GEMELO_AMBITO", "TF")
if ETQ not in AMBITOS:
    raise SystemExit(f"GEMELO_AMBITO={ETQ!r} no existe; opciones: {', '.join(AMBITOS)}")
CODIGOS = AMBITOS[ETQ]
MUNIS = {c: NOMBRES[c] for c in CODIGOS}
ISLA = "Canarias" if ETQ == "CAN" else "Tenerife"
