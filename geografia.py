"""Coordenadas de una parcela cuadrada y consulta de elevaciones DEM."""
import json
import math
from urllib.parse import urlencode
from urllib.request import urlopen
from calculos import _resolver

N = 9


def cuadricula(lat, lon, lado):
    metros_grado = 111195
    escala_lon = metros_grado * math.cos(math.radians(lat))
    x = [lado * i / (N - 1) for i in range(N)]
    latitudes = [lat + (y - lado / 2) / metros_grado for y in x]
    longitudes = [lon + (v - lado / 2) / escala_lon for v in x]
    if max(map(abs, latitudes)) > 85 or max(map(abs, longitudes)) > 180:
        raise ValueError('La parcela excede los límites del mapa.')
    return x, latitudes, longitudes


def obtener_elevaciones(latitudes, longitudes):
    # Open-Meteo devuelve una elevación por cada par de coordenadas.
    pares = [(a, b) for a in latitudes for b in longitudes]
    valores = []
    for inicio in range(0, len(pares), 50):
        lote = pares[inicio:inicio + 50]
        consulta = urlencode({'latitude': ','.join(f'{a:.7f}' for a, b in lote),
                              'longitude': ','.join(f'{b:.7f}' for a, b in lote)})
        with urlopen('https://api.open-meteo.com/v1/elevation?' + consulta, timeout=15) as respuesta:
            alturas = json.load(respuesta)['elevation']
        if len(alturas) != len(lote) or any(v is None or not math.isfinite(v) for v in alturas):
            raise ValueError('El proveedor no devolvió elevaciones completas.')
        valores.extend(alturas)
    return [valores[i:i + N] for i in range(0, len(valores), N)]


def leer_elevaciones(texto):
    # CSV de una cuadrícula regular: filas de sur a norte, columnas de oeste a este.
    filas = [[float(v.strip()) for v in fila.split(',')] for fila in texto.strip().splitlines()]
    if len(filas) != N or any(len(fila) != N for fila in filas):
        raise ValueError('Ingresa exactamente 9 filas de 9 elevaciones separadas por comas.')
    if any(not math.isfinite(v) or not -500 <= v <= 9000 for fila in filas for v in fila):
        raise ValueError('Elevaciones fuera de rango.')
    return filas


METROS_GRADO = 111195


def interpolar_puntos(registrados, centro, lado, latitudes, longitudes):
    """Superficie suave z = f(x, y) que pasa por el punto central y por los puntos registrados
    dentro del terreno (spline de placa delgada: mínima energía de flexión, sin picos artificiales)."""
    lat0, lon0, z0 = centro
    k = METROS_GRADO * math.cos(math.radians(lat0))
    margen = 0.6 * lado                      # semilado del terreno + 20 %
    pts = [(0.0, 0.0, z0)]
    for r in registrados:
        x, y = (r['lon'] - lon0) * k, (r['lat'] - lat0) * METROS_GRADO
        if abs(x) > margen or abs(y) > margen or math.hypot(x, y) < 1:   # fuera, o coincide con el centro
            continue
        pts.append((x, y, r['elevacion']))
    n = len(pts)
    if n < 3:
        raise ValueError(f'Se necesitan al menos 3 puntos (el central y 2 registrados dentro del terreno); hay {n}.')
    if n > 120:
        raise ValueError('Hay más de 120 puntos dentro del terreno; reduce la cantidad.')
    for a in range(n):
        for b in range(a):
            if math.hypot(pts[a][0] - pts[b][0], pts[a][1] - pts[b][1]) < 1:
                raise ValueError('Hay dos puntos a menos de 1 m de distancia; elimina uno.')
    # Los puntos no pueden estar alineados: se mide la distancia máxima a la recta entre los dos más lejanos.
    p, q = max(((a, b) for a in range(n) for b in range(a)),
               key=lambda ab: math.hypot(pts[ab[0]][0] - pts[ab[1]][0], pts[ab[0]][1] - pts[ab[1]][1]))
    dx, dy = pts[p][0] - pts[q][0], pts[p][1] - pts[q][1]
    largo = math.hypot(dx, dy)
    if max(abs(dx * (t[1] - pts[q][1]) - dy * (t[0] - pts[q][0])) / largo for t in pts) < 1:
        raise ValueError('Los puntos están alineados; agrega al menos uno fuera de la línea.')

    s = lado
    xs = [(t[0] / s, t[1] / s) for t in pts]
    phi = lambda d2: 0.0 if d2 == 0 else 0.5 * d2 * math.log(d2)        # r² ln r
    m = n + 3
    a_ = [[0.0] * m for _ in range(m)]
    b_ = [0.0] * m
    for i in range(n):
        for j in range(n):
            a_[i][j] = phi((xs[i][0] - xs[j][0]) ** 2 + (xs[i][1] - xs[j][1]) ** 2)
        a_[i][i] += 1e-6                                                # regularización mínima
        a_[i][n], a_[i][n + 1], a_[i][n + 2] = 1.0, xs[i][0], xs[i][1]
        a_[n][i], a_[n + 1][i], a_[n + 2][i] = 1.0, xs[i][0], xs[i][1]
        b_[i] = pts[i][2]
    try:
        sol = _resolver(a_, b_)
    except ValueError:
        raise ValueError('No se pudo interpolar: revisa que los puntos no estén repetidos ni alineados.')
    w, (c0, c1, c2) = sol[:n], sol[n:]
    z = []
    for la in latitudes:
        y = (la - lat0) * METROS_GRADO / s
        fila = []
        for lo in longitudes:
            x = (lo - lon0) * k / s
            fila.append(c0 + c1 * x + c2 * y + sum(wi * phi((x - px) ** 2 + (y - py) ** 2) for wi, (px, py) in zip(w, xs)))
        z.append(fila)
    if any(not math.isfinite(v) or not -500 <= v <= 9000 for fila in z for v in fila):
        raise ValueError('La interpolación produjo elevaciones fuera de rango; revisa las elevaciones de los puntos.')
    return z, n
