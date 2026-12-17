"""Gemelo v43: de qué exportación del corpus PENSARes salen la vulnerabilidad y los indicadores por sección.

Un solo sitio para la versión, en lugar de tenerla escrita en cada script. Hasta la v42 era la v12 (20261021); desde
la v43, la v13.1 (20261217), que corrige 3501603005 / 3501603008 y otras 11 secciones y usa el clima de AdapteCCa.
Desde la v44, la v13.2 (20261217), que cambia el criterio demográfico (mayores y menores sumados en personas) y el
climático de los escenarios futuros (los mismos tres indicadores que hoy, medidos contra el presente), y con ellos los
compuestos (DECISIONES_v13_2.md de la exportación). Clima, Atlas, censo, riesgos, IDV e IVCS son los de la v13.1.
Las copias están en datos/corpus_copias/ (las de la v12 se conservan). Para reconstruir con la v12:
    GEMELO_EXPORTACION=PENSARes_secciones_v12_20261021_ python scripts/<script>.py
"""
import os
from pathlib import Path

PREFIJO = os.environ.get("GEMELO_EXPORTACION", "PENSARes_secciones_v13_2_20261217_")
ETIQUETAS = {"v13_2_20261217": "v13.2 20261217", "v13_1_20261217": "v13.1 20261217"}   # v44: v13.2
ETIQUETA = next((v for k, v in ETIQUETAS.items() if k in PREFIJO),
                PREFIJO.split("secciones_")[-1].strip("_").replace("_", " "))
RUTA = Path(__file__).resolve().parents[1] / "datos/corpus_copias" / PREFIJO
# D-v13.1-1 de la exportación: 3501603047 (seccionado INE 2024) nace dentro de 3501603005, no de 3501603008, aunque el
# mayor solape de área con el seccionado canónico sea el de 03008 (52 %). Lo prueban los recuentos del INE.
PADRE_FORZADO = {"3501603047": "3501603005"}
