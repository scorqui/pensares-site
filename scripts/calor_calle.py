"""v46: calor sentido de hoy en la calle (UTCI al sol y a la sombra) en las zonas de «Pasea tu clima».

La física es la de Pasea tu clima (fisica.js y utci_poly.js, PENSARes), pasada a Python sin cambios:
  - posición del sol (hora oficial canaria);
  - radiación con cielo despejado (Hottel 1976; Liu y Jordan 1960);
  - temperatura radiante media de un punto de calle (suelo, muros y cielo, con el calentamiento de SOLWEIG 2016a);
  - UTCI con el polinomio de Bröde et al. (2012), coeficientes de pythermalcomfort (MIT).
Lo que se añade aquí:
  - el tiempo es la predicción horaria de AEMET para el municipio (temperatura, humedad, viento a 10 m y estado del
    cielo), no un día tipo;
  - la nubosidad (estado del cielo) quita sol directo y lo pasa en parte a difuso (Kasten y Czeplak 1980): es una
    aproximación, no una medida;
  - un «punto tipo» de calle: la mitad del cielo visible, asfalto; al sol, con el entorno soleado; a la sombra, sin sol
    directo y con la mitad del entorno soleado.
Es una estimación orientativa para cada zona, no un valor medido ni el de una calle concreta.
"""
import math
import datetime as dt
import xml.etree.ElementTree as ET

from utci_polinomio import utci_poly

R = math.pi / 180
SB = 5.67e-8


def _es_u(t):
    k = t + 273.15
    g = [-2836.5744, -6028.076559, 19.54263612, -.02737830188, .000016261698, 7.0229056e-10, -1.8680009e-13]
    e = 2.7150305 * math.log(k)
    for i in range(7):
        e += g[i] * k ** (i - 2)
    return math.exp(e) * .01


def utci(t, rh, mrt, v10):
    v = min(17, max(.5, v10))
    d = min(70, max(-30, mrt - t))
    return utci_poly(t, v, d, _es_u(t) * rh / 1000)


CAT = [(46, "Calor extremo"), (38, "Calor muy fuerte"), (32, "Calor fuerte"), (26, "Calor moderado"),
       (9, "Sin estrés térmico"), (0, "Frío leve"), (-99, "Frío")]


def categoria(u):
    return next(c for lim, c in CAT if u >= lim)


def utc_off(mes):
    return 1 if 4 <= mes <= 10 else 0


def sol(n, mes, h, lat, lon):
    """Como sol() de fisica.js, con el día del año n en vez del día tipo del mes."""
    B = 2 * math.pi * (n - 1 + (h - 12) / 24) / 365
    eot = 229.18 * (.000075 + .001868 * math.cos(B) - .032077 * math.sin(B) - .014615 * math.cos(2 * B) - .040849 * math.sin(2 * B))
    de = (.006918 - .399912 * math.cos(B) + .070257 * math.sin(B) - .006758 * math.cos(2 * B) + .000907 * math.sin(2 * B)
          - .002697 * math.cos(3 * B) + .00148 * math.sin(3 * B))
    ts = h - utc_off(mes) + eot / 60 + lon / 15
    H = (ts - 12) * 15 * R
    f = lat * R
    s = math.sin(f) * math.sin(de) + math.cos(f) * math.cos(de) * math.cos(H)
    alt = math.asin(max(-1, min(1, s)))
    H0 = math.acos(max(-1, min(1, -math.tan(f) * math.tan(de)))) / R / 15
    mid = 12 - eot / 60 - lon / 15 + utc_off(mes)
    return dict(alt=alt / R, orto=mid - H0, ocaso=mid + H0, mediodia=mid, altmax=90 - abs(lat - de / R), n=n)


def radiacion(s, z):
    if s["alt"] <= .5:
        return 0.0, 0.0
    A = z / 1000
    c = 1 / max(.05, math.sin(s["alt"] * R))
    a0 = .97 * (.4237 - .00821 * (6 - A) ** 2)
    a1 = .99 * (.5055 + .00595 * (6.5 - A) ** 2)
    k = 1.02 * (.2711 + .01858 * (2.5 - A) ** 2)
    I0 = 1367 * (1 + .033 * math.cos(2 * math.pi * s["n"] / 365))
    tb = a0 + a1 * math.exp(-k * c)
    I = I0 * tb
    D = I0 * math.sin(s["alt"] * R) * max(0, .271 - .294 * tb)
    return I, D


SUELO_ASFALTO = (.18, .95, .58, -9.78, 15)   # SUELO[1] de fisica.js
MURO = (.20, .90, .37, -3.41, 15)


def _calienta(k, s, h):
    if s["alt"] <= 0:
        return 0
    a = k[2] * s["altmax"] + k[3]
    p = (h - s["orto"]) / max(1, (k[4] + (s["mediodia"] - 12)) - s["orto"])
    return max(0, a) * max(0, math.sin(min(2, max(0, p)) * math.pi / 2))


def tmrt(t, rh, s, h, I, D, sd, sb, F=.5):
    """instante().tmrt de fisica.js: sd sol directo (0-1), sb entorno soleado (0-1), F cielo visible (0-1), asfalto."""
    Ta = t + 273.15
    ea = rh / 100 * 6.1078 * math.exp(17.27 * t / (t + 237.3))
    w = 46.5 * ea / Ta
    el = 1 - (1 + w) * math.exp(-math.sqrt(1.2 + 3 * w))
    Lc = el * SB * Ta ** 4
    al = max(0, s["alt"])
    fp = .308 * math.cos(al * R * (.998 - al * al / 50000))
    sn = math.sin(al * R)
    q = (SUELO_ASFALTO[0], SUELO_ASFALTO[1], _calienta(SUELO_ASFALTO, s, h))
    dM = _calienta(MURO, s, h)
    Gh = I * sn * sb + D * F
    Gm = .5 * (I * math.cos(al * R) * sb * .64 + D * F) + .5 * q[0] * Gh
    K = fp * I * sd + .5 * (F * D + (1 - F) * MURO[0] * Gm) + .5 * q[0] * Gh
    L = (.5 * (F * Lc + (1 - F) * (MURO[1] * SB * (Ta + dM * sb * .5) ** 4 + (1 - MURO[1]) * Lc))
         + .5 * (q[1] * SB * (Ta + q[2] * sb) ** 4 + (1 - q[1]) * (F * Lc + (1 - F) * SB * Ta ** 4)))
    return ((.7 * K + .97 * L) / (.97 * SB)) ** .25 - 273.15


# estado del cielo de AEMET (dos primeras cifras) -> fracción de cielo cubierto (aproximada)
NUBES = {11: 0, 12: .25, 13: .5, 14: .7, 15: .85, 16: 1, 17: .35, 81: 1, 82: .6, 83: .5}


def nubes(cod):
    try:
        c = int("".join(ch for ch in str(cod) if ch.isdigit())[:2])
    except ValueError:
        return .5
    if c in NUBES:
        return NUBES[c]
    return {2: .85, 3: .9, 4: .85, 5: .9, 6: .9, 7: .95}.get(c // 10, .5)   # con lluvia, nieve, tormenta...


def horas_aemet(xml_bytes):
    """[(fecha, hora, T, HR, viento m/s, estado del cielo)] de la predicción horaria por municipio de AEMET."""
    r = ET.fromstring(xml_bytes)
    out = []
    for dia in r.iter("dia"):
        f = dia.get("fecha")
        T = {e.get("periodo"): float(e.text) for e in dia.findall("temperatura") if e.text}
        H = {e.get("periodo"): float(e.text) for e in dia.findall("humedad_relativa") if e.text}
        V = {e.get("periodo"): float(e.findtext("velocidad") or "nan") for e in dia.findall("viento")}
        C = {e.get("periodo"): e.text for e in dia.findall("estado_cielo")}
        for p in sorted(T, key=int):
            if p in H:
                out.append((f, int(p), T[p], H[p], (V.get(p) or 0) / 3.6, C.get(p)))
    return out


def calor_zona(horas, lat, lon, cota=50):
    """UTCI por hora (8 a 20 h) al sol y a la sombra en un punto tipo de calle."""
    res = []
    for f, h, t, rh, v, cielo in horas:
        if not 8 <= h <= 20:
            continue
        a, m, d = (int(x) for x in f.split("-"))
        n = dt.date(a, m, d).timetuple().tm_yday
        s = sol(n, m, h, lat, lon)
        I, D = radiacion(s, cota)
        N = nubes(cielo)
        G = I * math.sin(max(0, s["alt"]) * R) + D
        Gn = G * (1 - .75 * N ** 3.4)                    # Kasten y Czeplak (1980)
        I2 = I * (1 - N)
        D2 = max(D, Gn - I2 * math.sin(max(0, s["alt"]) * R))
        u_sol = utci(t, rh, tmrt(t, rh, s, h, I2, D2, 1, 1), max(.5, v))
        u_som = utci(t, rh, tmrt(t, rh, s, h, I2, D2, 0, .5), max(.5, v))
        res.append(dict(fecha=f, hora=h, t=t, hr=rh, viento=round(v, 1), nubes=N, utci_sol=round(u_sol, 1), utci_sombra=round(u_som, 1)))
    return res


