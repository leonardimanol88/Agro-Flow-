"""Importación de DEM, delimitación y reportes."""
import io, math, json
from openpyxl import Workbook
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table
from reportlab.lib.styles import getSampleStyleSheet


def mascara_poligono(vertices, latitudes, longitudes):
    from shapely.geometry import Polygon, Point
    poligono = Polygon([(lon, lat) for lat, lon in vertices])
    if not poligono.is_valid or poligono.area <= 0:
        raise ValueError('Polígono inválido.')
    return [[poligono.covers(Point(lon, lat)) for lon in longitudes] for lat in latitudes]


def leer_dem(archivo, latitudes, longitudes):
    try:
        import numpy as np
        from rasterio.io import MemoryFile
        from rasterio.warp import transform
    except ImportError as e:
        raise ValueError("GeoTIFF no disponible: instala requirements-dem.txt en un entorno compatible.") from e
    with MemoryFile(archivo) as memoria, memoria.open() as dem:
        if not dem.crs:
            raise ValueError('El GeoTIFF debe tener sistema de coordenadas.')
        pares = [(lon, lat) for lat in latitudes for lon in longitudes]
        xs, ys = transform('EPSG:4326', dem.crs, *zip(*pares))
        valores = []
        for x, y in zip(xs, ys):
            fila, columna = dem.index(x, y)
            if not (0 <= fila < dem.height and 0 <= columna < dem.width):
                raise ValueError('El DEM no cubre toda la cuadrícula.')
            v = next(dem.sample([(x,y)], masked=True))[0]
            if np.ma.is_masked(v) or not math.isfinite(float(v)):
                raise ValueError('El DEM contiene datos faltantes.')
            valores.append(float(v))
        n = len(longitudes)
        return [valores[i:i+n] for i in range(0,len(valores),n)]


def reporte(datos, formato):
    salida = io.BytesIO()
    filas = [('Parcela',datos['name']),('Fecha',datos['created']),('Latitud',datos['lat']),('Longitud',datos['lon']),('Elevación central (m)',datos['elevation']),('Fuente',datos['source']),('Ejecutada por',datos.get('usuario') or '—'),('Lluvia (mm)',datos['rain']),('Área (m²)',datos['area']),('CN',datos['cn']),('Escurrimiento (m³)',datos['volume'])]
    mapas=json.loads(datos.get('resultados') or 'null') or {}
    cal=mapas.get('calculo') or {}; aj=cal.get('ajuste'); ig=cal.get('integrales')
    if aj:
        filas += [('Gradiente en el centro (fx, fy)', f"{aj['gradiente'][0]:.4f}, {aj['gradiente'][1]:.4f}"),
                  ('Pendiente en el centro (%)', round(aj['pendiente_pct'],2)),
                  ('Azimut de máximo descenso (°)', None if aj['azimut_descenso'] is None else round(aj['azimut_descenso'],1)),
                  ('Determinante del Hessiano', f"{aj['determinante']:.3e}"),
                  ('Ajuste cuadrático R²', None if aj['r2'] is None else round(aj['r2'],3))]
    ba=mapas.get('balance'); su=mapas.get('suelo')
    for clave,etiqueta in (('risk','Celdas con susceptibilidad alta o muy alta'),('erosion','Celdas con erosión potencial alta o muy alta')):
        v=[x for f in mapas.get(clave) or [] for x in f if x is not None]
        if v: filas.append((etiqueta, f"{sum(x>=2 for x in v)} de {len(v)} ({100*sum(x>=2 for x in v)/len(v):.1f} %)"))
    pc=mapas.get('puntos') or []
    if pc: filas.append(('Mayor punto de concentración', f"{'salida por el borde' if pc[0]['tipo']=='salida' else 'depresión'}, {pc[0]['acumulacion']} celdas aportantes, ≈ {pc[0]['volumen']:.0f} m³"))
    if su and su.get('origen')=='tabla':
        filas += [('Grupo hidrológico del suelo', f"{su['grupo']} (por {su['origen_grupo']})"), ('Cobertura', su['cobertura']), ('CN de tabla / final', f"{su['cn_tabla']} / {su['cn']:.1f}")]
    if ba:
        filas += [('Pérdidas iniciales Ia (mm)', round(ba['abstraccion_usada'],2)), ('Infiltración posterior F (mm)', round(ba['infiltracion_posterior'],2)), ('Infiltración posterior (m³)', round(ba['volumen']['infiltracion'],1))]
    if ig:
        filas += [('Área proyectada (m²)', round(ig['area_proyectada'],1)), ('Área de la superficie (m²)', round(ig['area_superficial'],1)), ('Elevación media (m)', round(ig['elevacion_media'],2))]
    if formato == 'xlsx':
        libro = Workbook(); hoja = libro.active; hoja.title = 'Resultados'
        for fila in filas: hoja.append(fila)
        hoja.append(['Estimaciones educativas, no mediciones de inundación.'])
        hoja.column_dimensions['A'].width = 40; hoja.column_dimensions['B'].width = 45
        from openpyxl.styles import PatternFill
        for clave in ('z','slopes','accum','risk','erosion'):
            if clave not in mapas: continue
            matriz=mapas[clave]; h=libro.create_sheet(clave)
            valores=[v for f in matriz for v in f if v is not None]; minimo=min(valores); maximo=max(valores)
            h.append(['Sur a norte (filas); oeste a este (columnas)'])
            for fila in matriz:
                h.append(fila)
                for celda in h[h.max_row]:
                    if celda.value is None: continue
                    t=(celda.value-minimo)/(maximo-minimo or 1)
                    celda.fill=PatternFill('solid',fgColor=f'{int(240-180*t):02X}{int(250-90*t):02X}{int(230-130*t):02X}')
        esc = mapas.get('escenarios')
        if esc:
            h = libro.create_sheet('Escenarios')
            h.append(['Escenario','Intensidad (mm/h)','Lluvia (mm)','Pérdidas iniciales Ia (mm)','Infiltración posterior F (mm)','Escurrimiento Q (mm)','Volumen escurrido (m³)','Volumen infiltrado (m³)',f"Celdas con flujo ≥ {esc['umbral']:.0f} m³"])
            for e in esc['lista']: h.append([e['nombre'],e['intensidad'],e['lluvia'],round(e['abstraccion'],3),round(e['infiltracion'],3),round(e['escurrimiento'],3),round(e['volumen_escurrido'],1),round(e['volumen_infiltrado'],1),e['celdas']])
            h.append([f"Duración: {esc['duracion']} h. Las rutas D8 no cambian con la lluvia; cambia cuántas celdas concentran flujo."])
        libro.save(salida)
    else:
        estilos = getSampleStyleSheet()
        contenido = [Paragraph('AgroFlow - Reporte técnico',estilos['Title']), Spacer(1,12), Table([[str(a),str(b)] for a,b in filas],colWidths=[180,290]), Spacer(1,12),Paragraph('Estimaciones educativas. No constituyen una predicción validada de inundación o erosión.',estilos['BodyText'])]
        esc = mapas.get('escenarios')
        if esc:
            contenido += [Spacer(1,12), Paragraph('Comparación de escenarios de lluvia', estilos['Heading2']),
                Table([['Escenario','mm/h','P (mm)','Q (mm)','F (mm)','Escurrido (m³)',f"Celdas >= {esc['umbral']:.0f} m³"]] +
                      [[e['nombre'],e['intensidad'],round(e['lluvia'],1),round(e['escurrimiento'],2),round(e['infiltracion'],2),round(e['volumen_escurrido'],1),e['celdas']] for e in esc['lista']])]
        from reportlab.graphics.shapes import Drawing, Rect, String, Line
        from reportlab.lib.colors import Color
        for clave,titulo in [('z','Elevación (m) y dirección D8'),('slopes','Pendiente (%)'),('accum','Acumulación (puntos)'),('risk','Susceptibilidad (índice)'),('erosion','Potencial de erosión (clase 0-3)')]:
            if clave not in mapas: continue
            matriz=mapas[clave]; valores=[v for f in matriz for v in f if v is not None]; minimo=min(valores); maximo=max(valores)
            dibujo=Drawing(400,190); paso=150/len(matriz)
            for i,fila in enumerate(matriz):
                for j,v in enumerate(fila):
                    if v is None: continue
                    t=(v-minimo)/(maximo-minimo or 1)
                    dibujo.add(Rect(20+j*paso,20+i*paso,paso,paso,fillColor=Color(.94-.7*t,.98-.35*t,.9-.5*t),strokeColor=None))
                    if clave=='z' and mapas['flow'][i][j]:
                        u,w=mapas['flow'][i][j]; dibujo.add(Line(20+(j+.5)*paso,20+(i+.5)*paso,20+(w+.5)*paso,20+(u+.5)*paso))
            dibujo.add(String(185,140,f'Mín: {minimo:.2f}')); dibujo.add(String(185,120,f'Máx: {maximo:.2f}')); dibujo.add(String(185,100,'Norte arriba'))
            contenido.extend([Paragraph(titulo,estilos['Heading2']),dibujo])
        SimpleDocTemplate(salida).build(contenido)
    salida.seek(0); return salida

def area_poligono(vertices, lat, lon):
    from shapely.geometry import Polygon
    p=Polygon([((b-lon)*111195*math.cos(math.radians(lat)),(a-lat)*111195) for a,b in vertices])
    if not p.is_valid or p.area<=0: raise ValueError('Polígono inválido')
    return p.area
