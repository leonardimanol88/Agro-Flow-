import math


def calcular_escurrimiento(intensidad, duracion, lado, cn):
    # Método SCS-CN: lluvia y lámina escurrida en milímetros.
    lluvia = intensidad * duracion
    s = 25400 / cn - 254
    if lluvia > 0.2 * s:
        escurrimiento = (lluvia - 0.2 * s)**2 / (lluvia + 0.8 * s)
    else:
        escurrimiento = 0

    area = lado**2
    volumen = escurrimiento * area / 1000
    return lluvia, escurrimiento, area, volumen


def analizar_terreno(z, paso, mascara=None):
    n = len(z)
    mascara = mascara or [[True]*n for _ in range(n)]
    pendientes = [[0.0] * n for _ in range(n)]
    destinos = [[None] * n for _ in range(n)]
    acumulacion = [[int(v) for v in fila] for fila in mascara]
    for i in range(n):
        for j in range(n):
            if not mascara[i][j]:
                pendientes[i][j] = None
                continue
            # Derivadas parciales por diferencias finitas.
            a, b = max(0, j-1), min(n-1, j+1)
            c, d = max(0, i-1), min(n-1, i+1)
            dx = (z[i][b] - z[i][a]) / ((b-a)*paso)
            dy = (z[d][j] - z[c][j]) / ((d-c)*paso)
            pendientes[i][j] = 100 * math.hypot(dx, dy)
            # D8: elegir el vecino con mayor descenso por metro.
            mejor = 0
            for u in range(max(0,i-1), min(n,i+2)):
                for v in range(max(0,j-1), min(n,j+2)):
                    if (u,v) == (i,j) or not mascara[u][v]:
                        continue
                    descenso = (z[i][j]-z[u][v]) / (paso*math.hypot(u-i,v-j))
                    if descenso > mejor:
                        mejor = descenso
                        destinos[i][j] = [u,v]
    # Procesar primero los puntos altos para acumular aportes aguas abajo.
    orden = sorted(((i,j) for i in range(n) for j in range(n)), key=lambda p:z[p[0]][p[1]], reverse=True)
    for i,j in orden:
        destino = destinos[i][j]
        if destino is not None:
            u,v = destino
            acumulacion[u][v] += acumulacion[i][j]
    return pendientes, destinos, acumulacion



# Calculo multivariable sobre la superficie z = f(x, y)
# Coordenadas: u = metros al este del centro, v = metros al norte del centro.
# Las filas de la cuadrícula crecen hacia el norte y las columnas hacia el este.

def _resolver(a, b):
    """Resuelve a·x = b por eliminación gaussiana con pivoteo parcial."""
    n = len(b)
    m = [fila[:] + [b[i]] for i, fila in enumerate(a)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(m[r][c]))
        if abs(m[p][c]) < 1e-12:
            raise ValueError('Sistema singular')
        m[c], m[p] = m[p], m[c]
        for r in range(c + 1, n):
            f = m[r][c] / m[c][c]
            for k in range(c, n + 1):
                m[r][k] -= f * m[c][k]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        x[i] = (m[i][n] - sum(m[i][k] * x[k] for k in range(i + 1, n))) / m[i][i]
    return x


def ajustar_superficie(z, paso, mascara):
    """Ajusta por mínimos cuadrados f(u,v) = c0 + c1 u + c2 v + c3 u² + c4 uv + c5 v²
    y calcula con derivadas parciales: gradiente, Hessiano y punto crítico."""
    n = len(z)
    a = paso * (n - 1) / 2            # semilado de la parcela (m)
    filas, ys = [], []
    for i in range(n):
        for j in range(n):
            if not mascara[i][j]:
                continue
            s, t = (j * paso - a) / a, (i * paso - a) / a   # coordenadas en [-1, 1]
            filas.append([1, s, t, s * s, s * t, t * t])
            ys.append(z[i][j])
    if len(ys) < 6:
        return None
    ata = [[sum(f[p] * f[q] for f in filas) for q in range(6)] for p in range(6)]
    atb = [sum(f[p] * y for f, y in zip(filas, ys)) for p in range(6)]
    try:
        b = _resolver(ata, atb)
    except ValueError:
        return None
    c = [b[0], b[1] / a, b[2] / a, b[3] / a**2, b[4] / a**2, b[5] / a**2]

    media = sum(ys) / len(ys)
    sst = sum((y - media) ** 2 for y in ys)
    sse = sum((y - sum(bk * fk for bk, fk in zip(b, f))) ** 2 for f, y in zip(filas, ys))
    r2 = 1 - sse / sst if sst > 1e-12 else None

    fx, fy = c[1], c[2]                                  # ∇f en el centro (u=v=0)
    fxx, fxy, fyy = 2 * c[3], c[4], 2 * c[5]             # Hessiano (constante)
    g = math.hypot(fx, fy)
    det = fxx * fyy - fxy ** 2                           # criterio de la segunda derivada
    azimut = math.degrees(math.atan2(-fx, -fy)) % 360 if g > 1e-12 else None

    critico = None
    if abs(det) > 1e-12:
        u = (-fx * fyy + fxy * fy) / det                 # resuelve H·(u,v) = -∇f
        v = (-fxx * fy + fx * fxy) / det
        tipo = 'silla' if det < 0 else ('minimo' if fxx > 0 else 'maximo')
        critico = dict(u=u, v=v, x=u + a, y=v + a, tipo=tipo,
                       z=c[0] + c[1] * u + c[2] * v + c[3] * u * u + c[4] * u * v + c[5] * v * v,
                       dentro=abs(u) <= a and abs(v) <= a)
    return dict(coef=c, r2=r2, gradiente=[fx, fy], pendiente_pct=100 * g,
                pendiente_grados=math.degrees(math.atan(g)), azimut_descenso=azimut,
                hessiano=[fxx, fxy, fyy], determinante=det, punto_critico=critico)


_ANILLO = [(-1, -1), (-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1)]


def puntos_criticos(z, mascara):
    """Máximos, mínimos (depresiones) y sillas discretos: ∇z ≈ 0 con vecindad completa."""
    n = len(z)
    resultado = []
    for i in range(1, n - 1):
        for j in range(1, n - 1):
            if not all(mascara[i + di][j + dj] for di, dj in [(0, 0)] + _ANILLO):
                continue
            dif = [z[i + di][j + dj] - z[i][j] for di, dj in _ANILLO]
            signos = [d > 0 for d in dif if d != 0]     # los empates se omiten
            if not signos:
                continue
            cambios = sum(signos[k] != signos[k - 1] for k in range(len(signos)))
            if len(signos) == 8 and all(signos):
                tipo = 'minimo'
            elif len(signos) == 8 and not any(signos):
                tipo = 'maximo'
            elif cambios >= 4:
                tipo = 'silla'
            else:
                continue
            resultado.append(dict(i=i, j=j, tipo=tipo))
    return resultado


def integrales_dobles(z, pendientes, paso, mascara):
    """∬ dA, ∬ √(1+|∇z|²) dA y ∬ z dA por la regla del trapecio en 2D."""
    n = len(z)
    completa = all(all(f) for f in mascara)
    peso1 = lambda k: 0.5 if k in (0, n - 1) else 1.0
    area = sup = suma_z = 0.0
    for i in range(n):
        for j in range(n):
            if not mascara[i][j]:
                continue
            w = (peso1(i) * peso1(j) if completa else 1.0) * paso ** 2
            g = pendientes[i][j] / 100
            area += w
            sup += w * math.sqrt(1 + g * g)
            suma_z += w * z[i][j]
    return dict(area_proyectada=area, area_superficial=sup, elevacion_media=suma_z / area)


def analisis_multivariable(z, paso, mascara, pendientes):
    n = len(z)
    puntos = [(z[i][j], i, j) for i in range(n) for j in range(n) if mascara[i][j]]
    zmax, zmin = max(puntos), min(puntos)
    return dict(ajuste=ajustar_superficie(z, paso, mascara),
                integrales=integrales_dobles(z, pendientes, paso, mascara),
                extremos=dict(max=dict(i=zmax[1], j=zmax[2], z=zmax[0]),
                              min=dict(i=zmin[1], j=zmin[2], z=zmin[0])),
                criticos=puntos_criticos(z, mascara))


# Suelo, cobertura e infiltración (SCS-CN con grupo hidrológico del suelo)
# ---------------------------------------------------------------------------
# Valores de referencia simplificados de las tablas SCS/NRCS (TR-55, condición de humedad media).
# Son orientativos: para un estudio real se debe consultar la tabla oficial y la edafología local.
GRUPO_POR_TEXTURA = {'arenoso': 'A', 'franco': 'B', 'limoso': 'C', 'arcilloso': 'D'}
INDICE_GRUPO = {'A': 0, 'B': 1, 'C': 2, 'D': 3}

CN_TABLA = {   # cobertura -> condición hidrológica (o None) -> CN para grupos (A, B, C, D)
    'suelo desnudo': {None: (77, 86, 91, 94)},
    'cultivo en hileras': {'mala': (72, 81, 88, 91), 'buena': (67, 78, 85, 89)},
    'cereales': {'mala': (65, 76, 84, 88), 'buena': (63, 75, 83, 87)},
    'leguminosas o pradera en rotación': {'mala': (66, 77, 85, 89), 'buena': (58, 72, 81, 85)},
    'pastizal': {'mala': (68, 79, 86, 89), 'regular': (49, 69, 79, 84), 'buena': (39, 61, 74, 80)},
    'pradera': {None: (30, 58, 71, 78)},
    'bosque': {'mala': (45, 66, 77, 83), 'regular': (36, 60, 73, 79), 'buena': (30, 55, 70, 77)},
    'camino de tierra': {None: (72, 82, 87, 89)},
    'camino de grava': {None: (76, 85, 89, 91)},
}
CULTIVOS = ('cultivo en hileras', 'cereales', 'leguminosas o pradera en rotación')
AJUSTE_PRACTICA = {'ninguna': 0, 'labranza de conservación': -2, 'curvas de nivel': -3, 'terrazas': -6}


def grupo_hidrologico(textura, infiltracion):
    """Grupo A–D. Si hay infiltración final medida (mm/h), manda sobre la textura."""
    if infiltracion is not None:
        grupo = 'A' if infiltracion > 7.62 else 'B' if infiltracion > 3.81 else 'C' if infiltracion > 1.27 else 'D'
        return grupo, 'infiltración medida'
    return GRUPO_POR_TEXTURA[textura], 'textura'


def _cn_tabla(cobertura, condicion, grupo):
    tabla = CN_TABLA[cobertura]
    if None in tabla:
        fila = tabla[None]
    elif condicion in tabla:
        fila = tabla[condicion]
    elif condicion in (None, '', 'regular'):       # sin dato o «regular» sin valor propio: promedio de mala y buena
        fila = tuple(round((a + b) / 2) for a, b in zip(tabla['mala'], tabla['buena']))
    else:
        fila = tabla['mala']
    return fila[INDICE_GRUPO[grupo]]


def cn_por_pendiente(cn2, s):
    """Sharpley–Williams: ajusta el CN de humedad media con la pendiente media s (m/m)."""
    cn3 = cn2 * math.exp(0.00673 * (100 - cn2))
    return (cn3 - cn2) / 3 * (1 - 2 * math.exp(-13.86 * s)) + cn2


def calcular_cn(parcela, pendiente_media=None, ajustar=True):
    textura = str(parcela.get('textura') or '').lower()
    cobertura = str(parcela.get('cobertura') or '').lower()
    condicion = str(parcela.get('superficie') or '').lower() or None
    practica = str(parcela.get('practicas') or '').lower() or 'ninguna'
    inf = parcela.get('infiltracion')
    inf = None if inf in (None, '') else float(inf)
    if cobertura in CN_TABLA and (inf is not None or textura in GRUPO_POR_TEXTURA):
        grupo, origen_grupo = grupo_hidrologico(textura, inf)
        cn_tabla = _cn_tabla(cobertura, condicion, grupo)
        delta = AJUSTE_PRACTICA.get(practica, 0) if cobertura in CULTIVOS else 0
        cn_base = min(98, max(30, cn_tabla + delta))
        usar_pendiente = ajustar and pendiente_media is not None
        cn = min(98, max(30, cn_por_pendiente(cn_base, pendiente_media))) if usar_pendiente else float(cn_base)
        return dict(origen='tabla', cn=cn, cn_tabla=cn_tabla, ajuste_practica=delta, cn_base=cn_base,
                    ajuste_pendiente=bool(usar_pendiente), pendiente_media=pendiente_media, grupo=grupo,
                    origen_grupo=origen_grupo, cobertura=cobertura, condicion=condicion, practica=practica, infiltracion=inf)
    if parcela.get('cn') not in (None, ''):
        return dict(origen='registrado', cn=float(parcela['cn']), infiltracion=inf)
    raise ValueError('La parcela necesita cobertura y textura (o infiltración medida), o un número de curva registrado, para el cálculo automático.')


def balance_hidrico(lluvia, cn, duracion, area, fc=None):
    """Balance SCS-CN (mm y m³): P = Ia + F + Q.
    Ia: pérdidas iniciales (intercepción, almacenamiento en depresiones e infiltración inicial);
    F: infiltración posterior al inicio del escurrimiento; Q: escurrimiento directo."""
    s = 25400 / cn - 254
    ia = 0.2 * s
    q = (lluvia - ia) ** 2 / (lluvia + 0.8 * s) if lluvia > ia else 0.0
    ia_usada = min(lluvia, ia)
    f = max(0.0, lluvia - ia - q)
    v = lambda mm: mm * area / 1000
    r = dict(retencion_maxima=s, abstraccion_inicial=ia, abstraccion_usada=ia_usada, escurrimiento=q,
             infiltracion_posterior=f, no_escurrida=lluvia - q,
             volumen=dict(escurrimiento=v(q), abstraccion=v(ia_usada), infiltracion=v(f), no_escurrida=v(lluvia - q)))
    if fc is not None:
        r['capacidad'] = fc * duracion
        r['excede_capacidad'] = f > fc * duracion
    return r


# ---------------------------------------------------------------------------
# Concentración de flujo y comparación de escenarios de lluvia
# ---------------------------------------------------------------------------
def concentracion(acumulacion, paso, q, umbral, mascara):
    """Volumen de escurrimiento que pasa por cada celda: V = (celdas aportantes)·paso²·Q/1000 (m³).
    Una celda «concentra flujo» si V ≥ umbral. Devuelve (V, máscara de concentración, nº de celdas, área en m²)."""
    n = len(acumulacion)
    celda = paso ** 2
    vol = [[acumulacion[i][j] * celda * q / 1000 for j in range(n)] for i in range(n)]
    marca = [[bool(mascara[i][j]) and vol[i][j] >= umbral for j in range(n)] for i in range(n)]
    celdas = sum(map(sum, marca))
    return vol, marca, celdas, celdas * celda


def escenarios_lluvia(intensidades, duracion, cn, area, acumulacion, paso, mascara, umbral, fc=None):
    """Compara lluvia baja, media y alta (intensidades de menor a mayor, misma duración y mismo CN)."""
    n = len(acumulacion)
    primera = [[0] * n for _ in range(n)]       # 0 = nunca; k = primer escenario (1 baja, 2 media, 3 alta) que la concentra
    lista = []
    for k, (nombre, intensidad) in enumerate(zip(('Baja', 'Media', 'Alta'), intensidades)):
        lluvia = intensidad * duracion
        b = balance_hidrico(lluvia, cn, duracion, area, fc)
        _, marca, celdas, area_conc = concentracion(acumulacion, paso, b['escurrimiento'], umbral, mascara)
        for i in range(n):
            for j in range(n):
                if marca[i][j] and primera[i][j] == 0:
                    primera[i][j] = k + 1
        lista.append(dict(nombre=nombre, intensidad=intensidad, lluvia=lluvia, abstraccion=b['abstraccion_usada'],
                          infiltracion=b['infiltracion_posterior'], escurrimiento=b['escurrimiento'],
                          volumen_escurrido=b['volumen']['escurrimiento'], volumen_infiltrado=b['volumen']['infiltracion'],
                          celdas=celdas, area_concentrada=area_conc, excede_capacidad=b.get('excede_capacidad')))
    return dict(umbral=umbral, duracion=duracion, lista=lista, primera=primera, celdas_total=sum(map(sum, mascara)))


# ---------------------------------------------------------------------------
# Susceptibilidad configurable y potencial de erosión
# ---------------------------------------------------------------------------
def susceptibilidad(pendientes, acumulacion, mascara, u_pend, u_acum1, u_acum2):
    """Índice heurístico 0–3: suma de (pendiente fuerte) + (acumulación moderada) + (acumulación alta)."""
    n = len(pendientes)
    return [[None if not mascara[i][j] else
             min(3, int(pendientes[i][j] >= u_pend) + int(acumulacion[i][j] >= u_acum1) + int(acumulacion[i][j] >= u_acum2))
             for j in range(n)] for i in range(n)]


def factor_ls(pendientes, acumulacion, paso, mascara):
    """Factor topográfico LS de Moore y Burch: (As/22.13)^0.4 · (sen β/0.0896)^1.3,
    con As = área aportante por unidad de ancho (m²/m) y β el ángulo de la pendiente.
    LS = 1 equivale a una parcela estándar (22.13 m de largo y 9 % de pendiente)."""
    n = len(pendientes)
    ls = [[None] * n for _ in range(n)]
    for i in range(n):
        for j in range(n):
            if not mascara[i][j]:
                continue
            tan_b = pendientes[i][j] / 100
            sen_b = tan_b / math.sqrt(1 + tan_b * tan_b)
            ls[i][j] = (acumulacion[i][j] * paso / 22.13) ** 0.4 * (sen_b / 0.0896) ** 1.3
    return ls


def clasificar(matriz, umbrales):
    """Clase 0–3 según tres umbrales ascendentes."""
    return [[None if v is None else sum(v >= t for t in umbrales) for v in fila] for fila in matriz]


def puntos_concentracion(destinos, acumulacion, z, paso, q, mascara, minimo, maximo=8):
    """Celdas donde el flujo termina (sin vecino más bajo) con acumulación apreciable:
    depresiones interiores (posible encharcamiento) y salidas por el borde (posible desbordamiento)."""
    n = len(z)
    puntos = []
    for i in range(n):
        for j in range(n):
            if mascara[i][j] and destinos[i][j] is None and acumulacion[i][j] >= minimo:
                borde = i in (0, n - 1) or j in (0, n - 1)
                puntos.append(dict(i=i, j=j, tipo='salida' if borde else 'depresion', acumulacion=acumulacion[i][j],
                                   z=z[i][j], volumen=acumulacion[i][j] * paso ** 2 * q / 1000))
    return sorted(puntos, key=lambda p: -p['acumulacion'])[:maximo]
