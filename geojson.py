"""Lectura de GeoJSON (RFC 7946: coordenadas [longitud, latitud, elevación opcional], WGS 84)."""
import json, math, unicodedata
from gestion import CAMPOS

SINONIMOS = {'nombre': ('nombre', 'name', 'nom', 'id'),
             'elevacion': ('elevacion', 'elevation', 'ele', 'altura', 'altitud', 'z', 'msnm'),
             'descripcion': ('descripcion', 'description', 'desc')}


def _clave(k):
    return unicodedata.normalize('NFKD', str(k)).encode('ascii', 'ignore').decode().lower().strip()


def _propiedades(props, campos):
    limpias = {_clave(k): v for k, v in (props or {}).items()}
    fila = {k: v for k, v in limpias.items() if k in campos and v not in (None, '')}
    for destino, nombres in SINONIMOS.items():
        if destino in campos and destino not in fila:
            for n in nombres:
                if limpias.get(n) not in (None, ''):
                    fila[destino] = limpias[n]
                    break
    return fila


def _geometrias(obj):
    t = obj.get('type') if isinstance(obj, dict) else None
    if t == 'FeatureCollection': return [(f.get('geometry'), f.get('properties')) for f in obj.get('features', [])]
    if t == 'Feature': return [(obj.get('geometry'), obj.get('properties'))]
    if t in ('Point', 'MultiPoint', 'Polygon', 'MultiPolygon'): return [(obj, {})]
    raise ValueError('El archivo no es un GeoJSON válido (se esperaba FeatureCollection, Feature o una geometría).')


def filas_desde_geojson(texto, tipo):
    """Convierte un GeoJSON en filas listas para gestion.guardar (puntos, estaciones o parcelas)."""
    if tipo not in ('puntos', 'estaciones', 'parcelas'):
        raise ValueError('La importación GeoJSON solo está disponible para puntos de elevación, estaciones y parcelas.')
    try:
        obj = json.loads(texto)
    except json.JSONDecodeError:
        raise ValueError('El archivo no es un JSON válido.')
    campos = {k for k, _ in CAMPOS[tipo]}
    filas, n = [], 0
    for geo, props in _geometrias(obj):
        if not geo: continue
        base, gt, co = _propiedades(props, campos), geo.get('type'), geo.get('coordinates')
        if tipo in ('puntos', 'estaciones'):
            candidatos = [co] if gt == 'Point' else co if gt == 'MultiPoint' else []
            for c in candidatos:
                n += 1
                fila = dict(base, lon=c[0], lat=c[1])
                if tipo == 'puntos' and 'elevacion' not in fila:
                    if len(c) < 3: raise ValueError(f'Elemento {n}: falta la elevación (tercera coordenada o propiedad «elevacion»).')
                    fila['elevacion'] = c[2]
                fila.setdefault('nombre', ('Punto' if tipo == 'puntos' else 'Estación') + f' {n}')
                filas.append(fila)
        else:
            poligonos = [co] if gt == 'Polygon' else co if gt == 'MultiPolygon' else []
            for pol in poligonos:
                n += 1
                anillo = pol[0]                                   # solo el contorno exterior; se ignoran huecos
                if anillo[0] == anillo[-1]: anillo = anillo[:-1]
                if len(anillo) < 3: raise ValueError(f'Elemento {n}: el polígono necesita al menos 3 vértices distintos.')
                vertices = [[c[1], c[0]] for c in anillo]         # [latitud, longitud]
                lats, lons = [v[0] for v in vertices], [v[1] for v in vertices]
                lat, lon = (max(lats) + min(lats)) / 2, (max(lons) + min(lons)) / 2
                lado = math.ceil(max((max(lats) - min(lats)) * 111195, (max(lons) - min(lons)) * 111195 * math.cos(math.radians(lat)))) + 2
                fila = dict(base, lat=lat, lon=lon, lado=max(10, lado), poligono=json.dumps(vertices))
                if 'elevacion' not in fila:
                    if all(len(c) > 2 for c in anillo): fila['elevacion'] = sum(c[2] for c in anillo) / len(anillo)
                    else: raise ValueError(f'Elemento {n}: falta la elevación (propiedad «elevacion» o tercera coordenada de los vértices).')
                fila.setdefault('nombre', f'Parcela {n}')
                filas.append(fila)
    if not filas:
        raise ValueError({'puntos': 'El archivo no contiene geometrías Point o MultiPoint.', 'estaciones': 'El archivo no contiene geometrías Point o MultiPoint.',
                          'parcelas': 'El archivo no contiene geometrías Polygon o MultiPolygon.'}[tipo])
    return filas
