"""Reportes técnicos por tema (RF-10): PDF y Excel construidos desde bloques comunes.
Bloques: ('titulo', t) · ('texto', t) · ('tabla', encabezados, filas) · ('mapa', matriz, titulo, opciones)
         · ('matriz', matriz, titulo, x) · ('barras', titulo, categorias, {serie: valores}, apilado, eje_y)"""
import io, json, math, statistics
from xml.sax.saxutils import escape
from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Circle, Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from gestion import listar_registros

TEMAS = {'topografia': 'Características topográficas', 'pendientes': 'Pendientes y elevaciones',
         'precipitacion': 'Precipitación pluvial', 'flujo': 'Dirección y acumulación del flujo',
         'escurrimiento': 'Volumen estimado de escurrimiento', 'susceptibilidad': 'Zonas susceptibles a inundación y erosión'}
NIVELES = ['Bajo', 'Moderado', 'Alto', 'Muy alto']
PALETA_RIESGO = ['EEF3EF', 'FDE68A', 'FB923C', 'B91C1C']
PALETA_EROSION = ['F3EFE0', 'F4D58D', 'E07A3F', '7F1D1D']
PALETA_ESCENARIOS = ['EEF3EF', 'FDE68A', 'FB923C', 'B91C1C']
SIN_DATOS = 'Esta simulación no guardó los datos necesarios para este reporte (se creó con una versión anterior). Ejecuta una simulación nueva.'
AVISO = ('Estimaciones educativas obtenidas con modelos matemáticos; no constituyen una predicción validada de inundación o erosión. '
         'Se distingue entre datos ingresados o de una fuente externa y resultados calculados por el modelo.')
_TR = str.maketrans({'≥': '>=', '≤': '<=', '≈': '~', '→': '->', '∇': 'grad ', '−': '-', '∬': 'int ', '×': 'x'})


def _f(v, d=2):
    if v is None: return '—'
    return f'{v:.{d}f}' if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v)

def _vals(m): return [v for fila in m for v in fila if v is not None]

def _escala(t):
    a, b = (240, 250, 230), (40, 140, 90)
    return '%02X%02X%02X' % tuple(int(a[k] + (b[k] - a[k]) * t) for k in range(3))

def _niveles(m, area):
    v = _vals(m); n = len(v) or 1
    cuenta = [sum(x == k for x in v) for k in range(4)]
    return [[NIVELES[k], cuenta[k], f'{100 * cuenta[k] / n:.1f}', f'{area * cuenta[k] / n:.0f}'] for k in range(4)], [100 * c / n for c in cuenta], cuenta[2] + cuenta[3], n


# ----------------------------------------------------------------------------- contenido por tema
def _topografia(d, m):
    b = [('titulo', 'Características topográficas del terreno'),
         ('tabla', ['Dato', 'Valor', 'Origen'], [
             ['Parcela', d['name'], 'Ingresado'], ['Fecha de la simulación', d['created'], 'Registro'],
             ['Ejecutada por', d.get('usuario') or '—', 'Registro'],
             ['Latitud del punto central (°)', _f(d['lat'], 6), 'Ingresado'], ['Longitud del punto central (°)', _f(d['lon'], 6), 'Ingresado'],
             ['Elevación del punto central (m s. n. m.)', _f(d['elevation']), 'Ingresado'],
             ['Fuente del relieve', d['source'], 'Dato de la fuente'], ['Área analizada (m²)', _f(d['area'], 1), 'Calculado']])]
    cal = m.get('calculo') or {}
    if 'z' not in m or not cal:
        return b + [('texto', SIN_DATOS)]
    ext, ig, aj = cal['extremos'], cal['integrales'], cal.get('ajuste')
    x = m['x']
    b.append(('tabla', ['Indicador', 'Valor'], [
        ['Elevación mínima (m)', f"{ext['min']['z']:.2f} en x = {x[ext['min']['j']]:.0f} m, y = {x[ext['min']['i']]:.0f} m"],
        ['Elevación máxima (m)', f"{ext['max']['z']:.2f} en x = {x[ext['max']['j']]:.0f} m, y = {x[ext['max']['i']]:.0f} m"],
        ['Desnivel (m)', _f(ext['max']['z'] - ext['min']['z'])], ['Elevación media (m)', _f(ig['elevacion_media'])],
        ['Área proyectada sobre la cuadrícula (m²)', _f(ig['area_proyectada'], 1)], ['Área de la superficie (m²)', _f(ig['area_superficial'], 1)],
        ['Incremento por relieve (%)', _f((ig['area_superficial'] / ig['area_proyectada'] - 1) * 100)]]))
    if aj:
        k = aj['coef']; pc = aj['punto_critico']
        b.append(('tabla', ['Superficie ajustada z = f(x, y) (cálculo multivariable)', 'Valor'], [
            ['f(u, v) = c0 + c1 u + c2 v + c3 u² + c4 uv + c5 v²', ', '.join(f'{c:.3e}' for c in k)],
            ['R² del ajuste', _f(aj['r2'], 3)], ['Gradiente en el centro (fx, fy)', f"{aj['gradiente'][0]:.4f}, {aj['gradiente'][1]:.4f}"],
            ['Pendiente en el centro', f"{aj['pendiente_pct']:.2f} % ({aj['pendiente_grados']:.2f}°)"],
            ['Azimut de máximo descenso (° desde el norte)', _f(aj['azimut_descenso'], 1)],
            ['Hessiano (fxx, fxy, fyy)', ', '.join(f'{h:.3e}' for h in aj['hessiano'])], ['D = fxx·fyy − fxy²', f"{aj['determinante']:.3e}"],
            ['Punto crítico', 'No existe (superficie casi plana)' if not pc else f"{pc['tipo']} en x = {pc['x']:.0f} m, y = {pc['y']:.0f} m, z = {pc['z']:.2f} m ({'dentro' if pc['dentro'] else 'fuera'} de la parcela)"]]))
    marcas = [(ext['max']['i'], ext['max']['j'], 'B42318'), (ext['min']['i'], ext['min']['j'], '1D4ED8')] + \
             [(p['i'], p['j'], '06B6D4') for p in cal['criticos'] if p['tipo'] == 'minimo']
    b.append(('mapa', m['z'], 'Mapa de elevación (m s. n. m.)', dict(marcas=marcas, x=x, unidad='m')))
    b.append(('texto', 'Rojo: punto más alto. Azul: punto más bajo. Celeste: depresión (mínimo local donde puede acumularse agua). Norte hacia arriba.'))
    return b


def _pendientes(d, m):
    b = [('titulo', 'Pendientes y elevaciones')]
    if 'slopes' not in m or 'z' not in m: return b + [('texto', SIN_DATOS)]
    sl = _vals(m['slopes']); gr = [math.degrees(math.atan(v / 100)) for v in sl]
    b.append(('tabla', ['Estadística', 'Pendiente (%)', 'Pendiente (°)'], [
        ['Mínima', _f(min(sl)), _f(min(gr))], ['Máxima', _f(max(sl)), _f(max(gr))], ['Media', _f(statistics.mean(sl)), _f(statistics.mean(gr))],
        ['Mediana', _f(statistics.median(sl)), _f(statistics.median(gr))]]))
    clases = [(0, 2, '0-2 %'), (2, 5, '2-5 %'), (5, 10, '5-10 %'), (10, 15, '10-15 %'), (15, 1e9, '>= 15 %')]
    conteos = [sum(lo <= v < hi for v in sl) for lo, hi, _ in clases]
    b.append(('tabla', ['Clase de pendiente', 'Celdas', 'Porcentaje', 'Área aprox. (m²)'],
              [[n, c, f'{100 * c / len(sl):.1f}', f"{d['area'] * c / len(sl):.0f}"] for (_, _, n), c in zip(clases, conteos)]))
    b.append(('barras', 'Distribución de pendientes', [n for _, _, n in clases], {'Celdas (%)': [100 * c / len(sl) for c in conteos]}, False, '% de celdas'))
    b.append(('mapa', m['slopes'], 'Mapa de pendientes (%)', dict(x=m['x'], unidad='%')))
    b.append(('matriz', m['z'], 'Matriz de elevaciones (m s. n. m.)', m['x']))
    b.append(('matriz', m['slopes'], 'Matriz de pendientes (%)', m['x']))
    return b


def _precipitacion(d, m):
    b = [('titulo', 'Precipitación pluvial')]
    inten = d['rain'] / d['duration'] if d['duration'] else None
    b.append(('tabla', ['Evento simulado', 'Valor', 'Origen'], [
        ['Precipitación acumulada (mm)', _f(d['rain']), 'Ingresado'], ['Duración (h)', _f(d['duration']), 'Ingresado'],
        ['Intensidad media (mm/h)', _f(inten), 'Calculado']]))
    esc = m.get('escenarios')
    if esc:
        b.append(('tabla', ['Escenario', 'Intensidad (mm/h)', 'Lluvia (mm)'], [[e['nombre'], _f(e['intensidad']), _f(e['lluvia'])] for e in esc['lista']]))
    pid = m.get('parcela_id')
    if pid is None:
        return b + [('texto', 'La simulación no se ejecutó con una parcela registrada, por lo que no hay serie histórica de lluvias asociada.')]
    ev = sorted((e for e in listar_registros('lluvias') if str(e.get('parcela')) == str(pid)), key=lambda e: e['inicio'])
    if not ev:
        return b + [('texto', 'La parcela no tiene eventos de lluvia registrados.')]
    mm = [e['mm'] for e in ev]
    b.append(('tabla', ['Serie histórica de la parcela', 'Valor'], [
        ['Eventos registrados', len(ev)], ['Precipitación total (mm)', _f(sum(mm))], ['Evento máximo (mm)', _f(max(mm))],
        ['Intensidad máxima (mm/h)', _f(max(e['intensidad'] for e in ev))], ['Duración media (h)', _f(statistics.mean(e['duracion'] for e in ev))]]))
    meses = {}
    for e in ev: meses[e['inicio'][:7]] = meses.get(e['inicio'][:7], 0) + e['mm']
    claves = sorted(meses)[-12:]
    b.append(('barras', 'Precipitación mensual registrada (últimos 12 meses con datos)', claves, {'mm': [meses[k] for k in claves]}, False, 'mm'))
    b.append(('tabla', ['Inicio', 'Fin', 'Precipitación (mm)', 'Duración (h)', 'Intensidad (mm/h)'],
              [[e['inicio'], e['fin'], _f(e['mm']), _f(e['duracion']), _f(e['intensidad'])] for e in ev[::-1][:40]]))
    if len(ev) > 40: b.append(('texto', f'Se muestran los 40 eventos más recientes de {len(ev)}.'))
    return b


_DIRS = {(1, 0): 'N', (1, 1): 'NE', (0, 1): 'E', (-1, 1): 'SE', (-1, 0): 'S', (-1, -1): 'SO', (0, -1): 'O', (1, -1): 'NO'}

def _flujo(d, m):
    b = [('titulo', 'Dirección y acumulación del flujo superficial')]
    if 'accum' not in m or 'flow' not in m: return b + [('texto', SIN_DATOS)]
    ac, fl, mk, n = m['accum'], m['flow'], m['mask'], len(m['accum'])
    um = m.get('umbrales') or {}; a1, a2 = um.get('acum1', 5), um.get('acum2', 15)
    va = [ac[i][j] for i in range(n) for j in range(n) if mk[i][j]]
    cl = [('1 celda', lambda v: v < 2), (f'2 a {a1 - 1:g} celdas', lambda v: 2 <= v < a1), (f'{a1:g} a {a2 - 1:g} celdas', lambda v: a1 <= v < a2), (f'>= {a2:g} celdas', lambda v: v >= a2)]
    b.append(('tabla', ['Estadística de acumulación', 'Valor'], [['Acumulación máxima (celdas)', max(va)], ['Acumulación media (celdas)', _f(statistics.mean(va))]]))
    b.append(('tabla', ['Clase de acumulación', 'Celdas', 'Porcentaje'], [[nom, sum(f(v) for v in va), f'{100 * sum(f(v) for v in va) / len(va):.1f}'] for nom, f in cl]))
    cuenta = {k: 0 for k in list(_DIRS.values()) + ['Sin salida']}
    for i in range(n):
        for j in range(n):
            if not mk[i][j]: continue
            cuenta[_DIRS[(fl[i][j][0] - i, fl[i][j][1] - j)] if fl[i][j] else 'Sin salida'] += 1
    b.append(('barras', 'Dirección del flujo D8 (celdas por dirección de descenso)', list(cuenta), {'Celdas': list(cuenta.values())}, False, 'celdas'))
    puntos = m.get('puntos') or []
    b.append(('mapa', ac, 'Acumulación de flujo (celdas aportantes) y direcciones D8',
              dict(flechas=fl, marcas=[(p['i'], p['j'], 'C2410C') for p in puntos], x=m['x'], unidad='celdas')))
    b.append(('texto', 'Las flechas indican el descenso hacia el vecino más bajo (D8). Círculos naranjas: puntos donde el flujo termina (depresión o salida por el borde).'))
    if puntos:
        b.append(('tabla', ['Punto de concentración', 'x (m)', 'y (m)', 'Elevación (m)', 'Celdas aportantes', 'Escurrimiento (m³)'],
                  [['Salida por el borde' if p['tipo'] == 'salida' else 'Depresión', f"{m['x'][p['j']]:.0f}", f"{m['x'][p['i']]:.0f}", _f(p['z']), p['acumulacion'], f"{p['volumen']:.0f}"] for p in puntos]))
    co = m.get('concentracion')
    if co: b.append(('texto', f"Concentración de flujo: {co['celdas']} celdas (aprox. {co['area']:.0f} m²) transportan más de {co['umbral']:.0f} m³ de escurrimiento en este evento."))
    if esc := m.get('escenarios'):
        b.append(('tabla', ['Escenario', 'Intensidad (mm/h)', 'Q (mm)', 'Escurrimiento (m³)', 'Celdas que concentran flujo'],
                  [[e['nombre'], _f(e['intensidad']), _f(e['escurrimiento']), f"{e['volumen_escurrido']:.0f}", e['celdas']] for e in esc['lista']]))
        b.append(('mapa', esc['primera'], 'Primer escenario en que cada celda concentra flujo', dict(x=m['x'], discreto=PALETA_ESCENARIOS, etiquetas=['Nunca', 'Desde baja', 'Desde media', 'Solo alta'])))
        b.append(('texto', 'Las rutas D8 dependen solo del terreno; con más lluvia crece la red de celdas con flujo suficiente para formar cauces.'))
    return b


def _escurrimiento(d, m):
    b = [('titulo', 'Volumen estimado de escurrimiento')]
    ba, su = m.get('balance'), m.get('suelo')
    if not ba: return b + [('tabla', ['Dato', 'Valor'], [['Precipitación (mm)', _f(d['rain'])], ['CN', _f(d['cn'])], ['Volumen escurrido (m³)', _f(d['volume'], 1)]]),
                            ('texto', 'Esta simulación no guardó el balance de agua (versión anterior); solo se conocen los datos anteriores.')]
    P, A = d['rain'], d['area']
    b.append(('tabla', ['Evento', 'Valor', 'Origen'], [['Intensidad media (mm/h)', _f(P / d['duration']), 'Calculado'], ['Duración (h)', _f(d['duration']), 'Ingresado'], ['Área (m²)', _f(A, 1), 'Calculado'],
                                                     ['Número de curva final', _f(d['cn'], 1), 'Estimado (modelo)']]))
    if su and su.get('origen') == 'tabla':
        b.append(('tabla', ['Número de curva (suelo y cobertura)', 'Valor'], [
            ['Grupo hidrológico del suelo', f"{su['grupo']} (por {su['origen_grupo']})"], ['Cobertura', su['cobertura']], ['Condición hidrológica', su.get('condicion') or '—'],
            ['Práctica agrícola', f"{su['practica']} ({su['ajuste_practica']:+d})"], ['CN de tabla', su['cn_tabla']], ['CN tras la práctica', su['cn_base']],
            ['Pendiente media usada (%)', _f(100 * su['pendiente_media']) if su['ajuste_pendiente'] else 'No se ajustó'], ['CN final', _f(su['cn'], 1)]]))
    v = ba['volumen']
    b.append(('tabla', ['Balance de agua', 'Lámina (mm)', 'Volumen (m³)', 'Origen'], [
        ['Lluvia P', _f(P), _f(P * A / 1000, 1), 'Ingresado'], ['Pérdidas iniciales Ia', _f(ba['abstraccion_usada']), _f(v['abstraccion'], 1), 'Estimado'],
        ['Infiltración posterior F', _f(ba['infiltracion_posterior']), _f(v['infiltracion'], 1), 'Estimado'], ['Escurrimiento Q', _f(ba['escurrimiento']), _f(v['escurrimiento'], 1), 'Estimado'],
        ['Agua no escurrida (P - Q)', _f(ba['no_escurrida']), _f(v['no_escurrida'], 1), 'Estimado']]))
    cats, ia, f_, q = ['Evento simulado'], [ba['abstraccion_usada']], [ba['infiltracion_posterior']], [ba['escurrimiento']]
    esc = m.get('escenarios')
    if esc:
        for e in esc['lista']:
            cats.append(f"{e['nombre']} ({e['intensidad']:g} mm/h)"); ia.append(e['abstraccion']); f_.append(e['infiltracion']); q.append(e['escurrimiento'])
    b.append(('barras', 'Reparto de la lluvia: Ia + F + Q = P (mm)', cats, {'Pérdidas iniciales (Ia)': ia, 'Infiltración posterior (F)': f_, 'Escurrimiento (Q)': q}, True, 'mm'))
    if esc:
        b.append(('tabla', ['Escenario', 'Intensidad (mm/h)', 'Lluvia (mm)', 'Q (mm)', 'Escurrimiento (m³)', 'Infiltración posterior (m³)'],
                  [[e['nombre'], _f(e['intensidad']), _f(e['lluvia']), _f(e['escurrimiento']), f"{e['volumen_escurrido']:.0f}", f"{e['volumen_infiltrado']:.0f}"] for e in esc['lista']]))
    if 'capacidad' in ba:
        b.append(('texto', f"Capacidad de infiltración registrada x duración = {ba['capacidad']:.2f} mm. " + ('La infiltración posterior estimada la supera: el escurrimiento real podría ser mayor que Q.' if ba['excede_capacidad'] else 'La infiltración posterior estimada no la supera.')))
    b.append(('texto', 'Método SCS-CN: P = Ia + F + Q. Ia agrupa intercepción, almacenamiento en depresiones e infiltración inicial. Es una estimación con el modelo, no una medición.'))
    return b


def _susceptibilidad(d, m):
    b = [('titulo', 'Zonas susceptibles a inundación y erosión')]
    if 'risk' not in m: return b + [('texto', SIN_DATOS)]
    um = m.get('umbrales')
    if um: b.append(('tabla', ['Umbral usado', 'Valor'], [['Pendiente fuerte desde (%)', um['pend']], ['Acumulación moderada desde (celdas)', um['acum1']], ['Acumulación alta desde (celdas)', um['acum2']],
                                                         ['Erosión LS moderada / alta / muy alta desde', ' / '.join(f'{v:g}' for v in um['ls'])]]))
    else: b.append(('texto', 'Se usaron los umbrales por defecto (pendiente 10 %, acumulación 5 y 15 celdas).'))
    A = d['area']
    filas_r, pct_r, altos_r, _ = _niveles(m['risk'], A)
    b.append(('tabla', ['Susceptibilidad (acumulación de agua)', 'Celdas', 'Porcentaje', 'Área aprox. (m²)'], filas_r))
    series = {'Susceptibilidad (% de celdas)': pct_r}
    altos_e = None
    if 'erosion' in m:
        filas_e, pct_e, altos_e, _ = _niveles(m['erosion'], A)
        b.append(('tabla', ['Potencial de erosión (factor LS)', 'Celdas', 'Porcentaje', 'Área aprox. (m²)'], filas_e)); series['Erosión potencial (% de celdas)'] = pct_e
    b.append(('barras', 'Superficie por nivel', NIVELES, series, False, '% de celdas'))
    b.append(('mapa', m['risk'], 'Mapa de susceptibilidad (0 a 3)', dict(x=m['x'], discreto=PALETA_RIESGO, etiquetas=NIVELES)))
    if 'erosion' in m: b.append(('mapa', m['erosion'], 'Mapa de potencial de erosión (0 a 3)', dict(x=m['x'], discreto=PALETA_EROSION, etiquetas=NIVELES)))
    filas = [['Celdas con susceptibilidad alta o muy alta', altos_r]] + ([['Celdas con erosión potencial alta o muy alta', altos_e]] if altos_e is not None else [])
    b.append(('tabla', ['Zonas que requieren atención', 'Celdas'], filas))
    puntos = m.get('puntos') or []
    if puntos:
        b.append(('tabla', ['Punto de concentración o desbordamiento', 'x (m)', 'y (m)', 'Celdas aportantes', 'Escurrimiento (m³)'],
                  [['Salida por el borde' if p['tipo'] == 'salida' else 'Depresión (posible encharcamiento)', f"{m['x'][p['j']]:.0f}", f"{m['x'][p['i']]:.0f}", p['acumulacion'], f"{p['volumen']:.0f}"] for p in puntos]))
    b.append(('texto', 'La susceptibilidad es un índice heurístico (pendiente + acumulación). El potencial de erosión usa el factor topográfico LS (Moore y Burch): es relativo y no estima pérdida de suelo en t/ha.'))
    return b

_CONSTRUCTORES = {'topografia': _topografia, 'pendientes': _pendientes, 'precipitacion': _precipitacion, 'flujo': _flujo, 'escurrimiento': _escurrimiento, 'susceptibilidad': _susceptibilidad}


# ----------------------------------------------------------------------------- PDF
def _t(s): return str(s).translate(_TR)
def _p(s, estilo): return Paragraph(escape(_t(s)), estilo)

def _dibujo_mapa(matriz, titulo, op):
    n = len(matriz); lado = 170; paso = lado / n; ox, oy = 35, 28
    dib = Drawing(480, 225)
    vals = _vals(matriz); mn, mx = min(vals), max(vals)
    disc = op.get('discreto')
    for i, fila in enumerate(matriz):
        for j, v in enumerate(fila):
            if v is None: continue
            hexa = disc[int(v)] if disc else _escala((v - mn) / ((mx - mn) or 1))
            dib.add(Rect(ox + j * paso, oy + i * paso, paso, paso, fillColor=colors.HexColor('#' + hexa), strokeColor=None))
    azul = colors.HexColor('#164e83')
    for i, fila in enumerate(op.get('flechas') or []):
        for j, dest in enumerate(fila):
            if not dest: continue
            x0, y0, x1, y1 = ox + (j + .5) * paso, oy + (i + .5) * paso, ox + (dest[1] + .5) * paso, oy + (dest[0] + .5) * paso
            dib.add(Line(x0, y0, x1, y1, strokeColor=azul, strokeWidth=.7))
            a = math.atan2(y1 - y0, x1 - x0)
            dib.add(Polygon([x1, y1, x1 - 3.5 * math.cos(a - .5), y1 - 3.5 * math.sin(a - .5), x1 - 3.5 * math.cos(a + .5), y1 - 3.5 * math.sin(a + .5)], fillColor=azul, strokeColor=None))
    for i, j, hexa in op.get('marcas') or []:
        dib.add(Circle(ox + (j + .5) * paso, oy + (i + .5) * paso, 4, fillColor=colors.HexColor('#' + hexa), strokeColor=colors.white, strokeWidth=.8))
    dib.add(Rect(ox, oy, lado, lado, fillColor=None, strokeColor=colors.HexColor('#7a8f85')))
    dib.add(String(ox, 208, _t(titulo), fontSize=9, fontName='Helvetica-Bold'))
    L = op.get('x', [0, 0])[-1]
    dib.add(String(ox, oy - 12, '0', fontSize=7)); dib.add(String(ox + lado - 18, oy - 12, f'{L:.0f} m', fontSize=7))
    dib.add(String(ox + lado / 2 - 5, oy - 12, 'x', fontSize=7)); dib.add(String(ox + lado + 6, oy + lado - 8, 'N ^', fontSize=7))
    lx = ox + lado + 40
    if disc:
        for k, et in enumerate(op.get('etiquetas') or []):
            dib.add(Rect(lx, oy + lado - 18 - k * 16, 12, 12, fillColor=colors.HexColor('#' + disc[k]), strokeColor=colors.HexColor('#7a8f85')))
            dib.add(String(lx + 18, oy + lado - 15 - k * 16, _t(et), fontSize=8))
    else:
        for k in range(30):
            dib.add(Rect(lx, oy + k * (lado / 30), 12, lado / 30 + .5, fillColor=colors.HexColor('#' + _escala(k / 29)), strokeColor=None))
        dib.add(String(lx + 18, oy + lado - 6, f'{mx:.2f} {op.get("unidad", "")}', fontSize=8)); dib.add(String(lx + 18, oy, f'{mn:.2f} {op.get("unidad", "")}', fontSize=8))
    return dib

_BARRAS_SIMPLES = ['#16765c', '#e07a3f', '#6bb6a0', '#c9d8d0']
_BARRAS_APILADAS = ['#c9d8d0', '#6bb6a0', '#16765c', '#e07a3f']   # la última capa (Q) en el tono más oscuro

def _dibujo_barras(titulo, cats, series, apilado, eje):
    dib = Drawing(480, 235)
    bc = VerticalBarChart(); bc.x, bc.y, bc.width, bc.height = 55, 45, 400, 140
    bc.data = [[float(v) for v in s] for s in series.values()]
    bc.categoryAxis.categoryNames = [_t(c) for c in cats]; bc.categoryAxis.labels.fontSize = 7
    bc.categoryAxis.labels.angle = 0 if len(cats) <= 5 else 30
    bc.categoryAxis.labels.dy = -2 if len(cats) <= 5 else -10
    bc.valueAxis.labels.fontSize = 7; bc.valueAxis.valueMin = 0
    if apilado: bc.categoryAxis.style = 'stacked'
    paleta = _BARRAS_APILADAS if apilado else _BARRAS_SIMPLES
    for k in range(len(series)): bc.bars[k].fillColor = colors.HexColor(paleta[k % 4])
    dib.add(bc)
    dib.add(String(10, 218, _t(titulo), fontSize=9, fontName='Helvetica-Bold'))
    x = 55
    for k, nom in enumerate(series):
        dib.add(Rect(x, 200, 9, 9, fillColor=colors.HexColor(paleta[k % 4]), strokeColor=None)); dib.add(String(x + 13, 201, _t(nom), fontSize=7)); x += 25 + 4.2 * len(nom)
    dib.add(String(10, 188, _t(eje), fontSize=7))
    return dib

def _render_pdf(secciones, d):
    est = getSampleStyleSheet(); celda = est['BodyText'].clone('celda'); celda.fontSize = 7.5; celda.leading = 9
    cab = celda.clone('cab'); cab.fontName = 'Helvetica-Bold'; cab.textColor = colors.white
    salida = io.BytesIO()
    doc = SimpleDocTemplate(salida, leftMargin=40, rightMargin=40, topMargin=40, bottomMargin=40, title='AgroFlow - Reporte técnico')
    ancho = 515
    cont = [_p('AgroFlow - Reporte técnico', est['Title']), _p(f"Parcela: {d['name']} · Simulación #{d['id']} · {d['created']} · Usuario: {d.get('usuario') or '—'}", est['BodyText']), Spacer(1, 6)]
    for k, (_, _, bloques) in enumerate(secciones):
        if k: cont.append(PageBreak())
        for b in bloques:
            t = b[0]
            if t == 'titulo': cont.append(_p(b[1], est['Heading1']))
            elif t == 'texto': cont += [_p(b[1], est['BodyText']), Spacer(1, 4)]
            elif t == 'tabla':
                enc, filas = b[1], b[2]; nc = len(enc)
                anchos = [ancho / nc] * nc if nc == 1 else ([ancho * .45, ancho * .55] if nc == 2 else [ancho * .34] + [ancho * .66 / (nc - 1)] * (nc - 1))
                tabla = Table([[_p(c, cab) for c in enc]] + [[_p(c, celda) for c in f] for f in filas], colWidths=anchos, repeatRows=1)
                tabla.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#16765c')), ('GRID', (0, 0), (-1, -1), .4, colors.HexColor('#c9d8d0')),
                                           ('VALIGN', (0, 0), (-1, -1), 'TOP'), ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f1f5f3')])]))
                cont += [tabla, Spacer(1, 8)]
            elif t == 'mapa': cont += [_dibujo_mapa(b[1], b[2], b[3]), Spacer(1, 4)]
            elif t == 'barras': cont += [_dibujo_barras(*b[1:]), Spacer(1, 4)]
            elif t == 'matriz':
                m, titulo, x = b[1], b[2], b[3]; n = len(m)
                filas = [['y \\ x'] + [f'{v:.0f}' for v in x]] + [[f'{x[i]:.0f}'] + [('' if v is None else f'{v:.1f}') for v in m[i]] for i in range(n - 1, -1, -1)]
                tabla = Table([[_p(c, celda) for c in f] for f in filas], colWidths=[ancho / (n + 1)] * (n + 1))
                tabla.setStyle(TableStyle([('GRID', (0, 0), (-1, -1), .3, colors.HexColor('#c9d8d0')), ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#eaf5ef')), ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#eaf5ef'))]))
                cont += [_p(titulo + ' (norte arriba; filas y, columnas x en metros)', est['Heading3']), tabla, Spacer(1, 8)]
    cont += [Spacer(1, 8), _p(AVISO, est['BodyText'])]
    doc.build(cont); salida.seek(0); return salida


# ----------------------------------------------------------------------------- Excel
def _render_xlsx(secciones, d):
    libro = Workbook(); libro.remove(libro.active)
    cab = PatternFill('solid', fgColor='16765C')
    for nombre, _, bloques in secciones:
        ws = libro.create_sheet(nombre[:31]); r = 1
        ws.column_dimensions['A'].width = 46
        for c in 'BCDEFGHIJK': ws.column_dimensions[c].width = 18
        for b in bloques:
            t = b[0]
            if t == 'titulo': ws.cell(r, 1, b[1]).font = Font(bold=True, size=14); r += 2
            elif t == 'texto':
                c = ws.cell(r, 1, b[1]); c.alignment = Alignment(wrap_text=True, vertical='top'); ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6); ws.row_dimensions[r].height = 15 * (1 + len(b[1]) // 110); r += 2
            elif t == 'tabla':
                for j, e in enumerate(b[1]):
                    c = ws.cell(r, j + 1, e); c.font = Font(bold=True, color='FFFFFF'); c.fill = cab; c.alignment = Alignment(wrap_text=True)
                r += 1
                for f in b[2]:
                    for j, v in enumerate(f): ws.cell(r, j + 1, v).alignment = Alignment(wrap_text=True, vertical='top')
                    r += 1
                r += 1
            elif t in ('mapa', 'matriz'):
                m = b[1]; titulo = b[2]; op = b[3] if t == 'mapa' else {}
                ws.cell(r, 1, titulo + ' (filas: y de sur a norte; columnas: x de oeste a este)').font = Font(bold=True); r += 1
                vals = _vals(m); mn, mx = min(vals), max(vals); disc = op.get('discreto')
                for fila in m:
                    for j, v in enumerate(fila):
                        c = ws.cell(r, j + 1, v)
                        if v is not None and t == 'mapa':
                            c.fill = PatternFill('solid', fgColor=disc[int(v)] if disc else _escala((v - mn) / ((mx - mn) or 1)))
                    r += 1
                if disc and op.get('etiquetas'): ws.cell(r, 1, 'Niveles: ' + ', '.join(f'{k} = {e}' for k, e in enumerate(op['etiquetas']))); r += 1
                r += 1
            elif t == 'barras':
                _, titulo, cats, series, apilado, eje = b
                ws.cell(r, 1, titulo).font = Font(bold=True); r += 1
                ini = r
                ws.cell(r, 1, 'Categoría').font = Font(bold=True)
                for j, nom in enumerate(series): ws.cell(r, j + 2, nom).font = Font(bold=True)
                for i, cat in enumerate(cats):
                    ws.cell(r + 1 + i, 1, cat)
                    for j, vals in enumerate(series.values()): ws.cell(r + 1 + i, j + 2, round(float(vals[i]), 3))
                gr = BarChart(); gr.type = 'col'; gr.title = titulo; gr.y_axis.title = eje; gr.height, gr.width = 7.5, 16
                if apilado: gr.grouping = 'stacked'; gr.overlap = 100
                gr.add_data(Reference(ws, min_col=2, max_col=1 + len(series), min_row=ini, max_row=ini + len(cats)), titles_from_data=True)
                gr.set_categories(Reference(ws, min_col=1, min_row=ini + 1, max_row=ini + len(cats)))
                ws.add_chart(gr, f'A{ini + len(cats) + 2}'); r = ini + len(cats) + 2 + 17
        ws.cell(r, 1, AVISO).alignment = Alignment(wrap_text=True); ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6); ws.row_dimensions[r].height = 45
    salida = io.BytesIO(); libro.save(salida); salida.seek(0); return salida


def reporte_tema(datos, formato, tema):
    m = json.loads(datos.get('resultados') or 'null') or {}
    claves = list(TEMAS) if tema == 'todos' else [tema]
    hojas = {'topografia': 'Topografía', 'pendientes': 'Pendientes', 'precipitacion': 'Precipitación', 'flujo': 'Flujo', 'escurrimiento': 'Escurrimiento', 'susceptibilidad': 'Susceptibilidad'}
    secciones = [(hojas[k], TEMAS[k], _CONSTRUCTORES[k](datos, m)) for k in claves]
    return _render_pdf(secciones, datos) if formato == 'pdf' else _render_xlsx(secciones, datos)
