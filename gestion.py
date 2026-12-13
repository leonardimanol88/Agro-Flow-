"""Registro persistente de parcelas, estaciones y eventos de lluvia."""
import json, math
from datetime import datetime
from contextlib import closing
from base_datos import conectar

CAMPOS = {
 'parcelas': [('nombre','Nombre'),('lat','Latitud'),('lon','Longitud'),('elevacion','Elevación (m)'),('lado','Lado (m)'),('descripcion','Descripción'),('suelo','Tipo de suelo'),('textura','Textura'),('infiltracion','Infiltración (mm/h)'),('permeabilidad','Permeabilidad'),('cultivo','Cultivo'),('cobertura','Cobertura'),('superficie','Condición hidrológica de la cobertura'),('practicas','Prácticas agrícolas'),('cn','Número de curva'),('poligono','Polígono JSON [lat,lon]')],
 'puntos': [('nombre','Nombre / etiqueta'),('lat','Latitud'),('lon','Longitud'),('elevacion','Elevación (m s. n. m.)'),('descripcion','Descripción')],
 'estaciones': [('nombre','Nombre'),('lat','Latitud'),('lon','Longitud'),('descripcion','Descripción')],
 'lluvias': [('parcela','ID parcela'),('estacion','ID estación (opcional)'),('inicio','Inicio ISO (AAAA-MM-DD HH:MM)'),('fin','Fin ISO (AAAA-MM-DD HH:MM)'),('mm','Precipitación (mm)')]
}

OPCIONES = {'parcelas': {
    'textura': ['arenoso', 'franco', 'limoso', 'arcilloso'],
    'cobertura': ['suelo desnudo', 'cultivo en hileras', 'cereales', 'leguminosas o pradera en rotación', 'pastizal', 'pradera', 'bosque', 'camino de tierra', 'camino de grava'],
    'superficie': ['mala', 'regular', 'buena'],
    'practicas': ['ninguna', 'labranza de conservación', 'curvas de nivel', 'terrazas']}}

def iniciar(c):
    c.execute('CREATE TABLE IF NOT EXISTS registros(id INTEGER PRIMARY KEY, tipo TEXT NOT NULL, datos TEXT NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS cambios(id INTEGER PRIMARY KEY, registro INTEGER, tipo TEXT, accion TEXT, datos TEXT, fecha TEXT DEFAULT CURRENT_TIMESTAMP)')

def listar_registros(tipo):
    with closing(conectar()) as c:
        iniciar(c)
        return [dict(id=r['id'], **json.loads(r['datos'])) for r in c.execute('SELECT * FROM registros WHERE tipo=? ORDER BY id DESC',(tipo,))]

def guardar(tipo, datos, identificador=None):
    if tipo not in CAMPOS: raise ValueError('Tipo inválido')
    d={k:'' if datos.get(k) is None else str(datos.get(k)).strip() for k,_ in CAMPOS[tipo]}
    def numero(k, minimo, maximo):
        v=float(d[k]);
        if not math.isfinite(v) or not minimo<=v<=maximo: raise ValueError('Valor inválido: '+k)
        d[k]=v
    if tipo in ('parcelas','estaciones','puntos'):
        if not d['nombre']: raise ValueError('Nombre obligatorio')
        numero('lat',-84,84); numero('lon',-180,180)
    if tipo=='puntos': numero('elevacion',-500,9000)
    if tipo=='parcelas':
        numero('elevacion',-500,9000); numero('lado',10,1000)
        for k,opciones in OPCIONES['parcelas'].items():
            d[k]='' if d[k].lower()=='none' else d[k].lower()
            if d[k] and d[k] not in opciones: raise ValueError(f'Valor inválido en {k}. Opciones: '+', '.join(opciones))
        if d['cn']: numero('cn',30,98)
        elif not (d['cobertura'] and (d['textura'] or d['infiltracion'])): raise ValueError('Indica el número de curva, o bien la cobertura y la textura (o infiltración) para calcularlo.')
        if d['infiltracion']: numero('infiltracion',0,10000)
        d['area']=d['lado']**2
        if d['poligono']:
            from extras import area_poligono
            d['area']=area_poligono(json.loads(d['poligono']),d['lat'],d['lon'])
    if tipo=='lluvias':
        numero('mm',0,100000)
        inicio=datetime.fromisoformat(d['inicio']); fin=datetime.fromisoformat(d['fin'])
        d['duracion']=(fin-inicio).total_seconds()/3600
        if d['duracion']<=0: raise ValueError('Fin debe ser posterior al inicio')
        d['intensidad']=d['mm']/d['duracion']
        if not any(str(p['id'])==d['parcela'] for p in listar_registros('parcelas')): raise ValueError('Parcela inexistente')
        if d['estacion'] and not any(str(p['id'])==d['estacion'] for p in listar_registros('estaciones')): raise ValueError('Estación inexistente')
    with closing(conectar()) as c:
        iniciar(c); contenido=json.dumps(d,ensure_ascii=False)
        if identificador:
            if not c.execute('UPDATE registros SET datos=? WHERE id=? AND tipo=?',(contenido,identificador,tipo)).rowcount: raise ValueError('Registro inexistente')
        else: identificador=c.execute('INSERT INTO registros(tipo,datos) VALUES(?,?)',(tipo,contenido)).lastrowid
        c.execute('INSERT INTO cambios(registro,tipo,accion,datos) VALUES(?,?,?,?)',(identificador,tipo,'guardar',contenido)); c.commit()

def eliminar(tipo, identificador):
    with closing(conectar()) as c:
        iniciar(c)
        fila=c.execute('SELECT datos FROM registros WHERE id=? AND tipo=?',(identificador,tipo)).fetchone()
        if fila:
            c.execute('INSERT INTO cambios(registro,tipo,accion,datos) VALUES(?,?,?,?)',(identificador,tipo,'eliminar',fila[0])); c.execute('DELETE FROM registros WHERE id=?',(identificador,)); c.commit()

def historial(tipo):
    with closing(conectar()) as c:
        iniciar(c); return [dict(r) for r in c.execute('SELECT * FROM cambios WHERE tipo=? ORDER BY id DESC LIMIT 100',(tipo,))]
