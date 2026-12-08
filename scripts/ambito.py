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

ETQ = os.environ.get("GEMELO_AMBITO", "TF")
if ETQ not in AMBITOS:
    raise SystemExit(f"GEMELO_AMBITO={ETQ!r} no existe; opciones: {', '.join(AMBITOS)}")
CODIGOS = AMBITOS[ETQ]
MUNIS = {c: NOMBRES[c] for c in CODIGOS}
ISLA = "Tenerife"
