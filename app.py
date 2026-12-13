import os
import json, base64, sqlite3, secrets
from functools import wraps
from flask import session, redirect, send_file, abort
from extras import leer_dem, mascara_poligono, reporte
from usuarios import registrar, autenticar, listar, cambiar_rol, rol_actual, eliminar_usuario, restablecer_clave, cambiar_clave
from reportes import reporte_tema, TEMAS
from permisos import puede, PERMISOS, ETIQUETAS, ROLES
from gestion import CAMPOS, OPCIONES, listar_registros, guardar, eliminar, historial
from respaldos import respaldar
from base_datos import conectar
import math
from flask import Flask, render_template, request, jsonify
from base_datos import consultar_historial, guardar_simulacion
from calculos import calcular_escurrimiento, analizar_terreno, analisis_multivariable, calcular_cn, balance_hidrico, concentracion, escenarios_lluvia, susceptibilidad, factor_ls, clasificar, puntos_concentracion
from geografia import cuadricula, obtener_elevaciones, leer_elevaciones, interpolar_puntos, N

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 24 * 1024 * 1024
app.secret_key = os.environ.get('SECRET_KEY') or secrets.token_hex(32)
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax')

@app.before_request
def proteger():
    if request.endpoint in ('static','login'): return
    if not session.get('user'):
        return (jsonify(error='Inicia sesión.'),401) if request.path.startswith('/api/') else redirect('/login')
    session['role']=rol_actual(session['user'])
    if not session['role']:
        session.clear(); return redirect('/login')
    try: respaldar()
    except OSError: app.logger.exception('Error de respaldo')
    if request.method != 'GET' and request.headers.get('Origin') and request.headers['Origin'] != request.host_url.rstrip('/'):
        abort(403)

@app.route('/login', methods=['GET','POST'])
def login():
    error=''
    if request.method=='POST':
        u=autenticar(request.form.get('username',''),request.form.get('password',''))
        if u:
            session.clear(); session['user']=u['username']; session['role']=u['role']; return redirect('/')
        error='Credenciales incorrectas.'
    return render_template('login.html',error=error)

@app.post('/logout')
def logout():
    session.clear(); return redirect('/login')

@app.route('/cuenta',methods=['GET','POST'])
def cuenta():
    error=mensaje=''
    if request.method=='POST':
        try:
            if request.form['nueva']!=request.form['confirmar']: raise ValueError('La confirmación no coincide.')
            cambiar_clave(session['user'],request.form['actual'],request.form['nueva']); mensaje='Contraseña actualizada.'
        except ValueError as e: error=str(e)
    return render_template('cuenta.html',error=error,mensaje=mensaje)

@app.route('/usuarios',methods=['GET','POST'])
def usuarios():
    if not puede(session.get('role'),'usuarios'): abort(403)
    error=mensaje=''
    if request.method=='POST':
        try:
            accion=request.form.get('accion','')
            if accion=='eliminar': eliminar_usuario(int(request.form['id']),session['user']); mensaje='Usuario eliminado.'
            elif accion=='clave': restablecer_clave(int(request.form['id']),request.form['password']); mensaje='Contraseña restablecida.'
            elif request.form.get('id'): cambiar_rol(int(request.form['id']),request.form['role'],session['user']); mensaje='Rol actualizado.'
            else: registrar(request.form['username'],request.form['password'],request.form['role']); mensaje='Usuario creado.'
        except sqlite3.IntegrityError: error='Ya existe un usuario con ese nombre.'
        except ValueError as e: error=str(e)
    return render_template('usuarios.html',usuarios=listar(),error=error,mensaje=mensaje,roles=ROLES,permisos=PERMISOS,etiquetas=ETIQUETAS)

@app.get('/reporte/<int:identificador>/<formato>')
def exportar(identificador,formato):
    if formato not in ('pdf','xlsx'): abort(404)
    with conectar() as c: fila=c.execute('SELECT * FROM simulations WHERE id=?',(identificador,)).fetchone()
    if fila is None: abort(404)
    tema=request.args.get('tema','general')
    if tema not in ('general','todos',*TEMAS): abort(404)
    archivo=reporte(dict(fila),formato) if tema=='general' else reporte_tema(dict(fila),formato,tema)
    return send_file(archivo,download_name=f'agroflow-{identificador}-{tema}.{formato}',as_attachment=True)


@app.get('/')
def home():
    return render_template('index.html', puede_simular=puede(session.get('role'),'simular'), puede_parcelas=puede(session.get('role'),'editar:parcelas'))

@app.get('/api/elevacion')
def elevacion():
    # Elevación sugerida (DEM) para un punto; el usuario puede reemplazarla por una medición.
    try:
        lat, lon = float(request.args['lat']), float(request.args['lon'])
        if not (-84 <= lat <= 84 and -180 <= lon <= 180): raise ValueError
    except (KeyError, ValueError):
        return jsonify(error='Coordenadas inválidas.'), 400
    try: return jsonify(elevation=obtener_elevaciones([lat],[lon])[0][0])
    except Exception: return jsonify(error='No se pudo consultar Open-Meteo. Ingresa la elevación manualmente.'), 502

@app.get('/api/history')
def history():
    return jsonify(consultar_historial())

@app.get('/api/simulacion/<int:identificador>')
def ver_simulacion(identificador):
    if not puede(session.get('role'),'reportes'): abort(403)
    with conectar() as c: fila=c.execute('SELECT * FROM simulations WHERE id=?',(identificador,)).fetchone()
    if fila is None: return jsonify(error='La simulación no existe.'),404
    r = json.loads(fila['resultados'] or 'null') or {}
    necesarias = ('z','slopes','flow','accum','risk','x','mask','latitudes','longitudes','calculo','balance','erosion','umbrales','puntos')
    if any(r.get(k) is None for k in necesarias):
        return jsonify(error='Esta simulación es de una versión anterior y no guardó sus mapas.'),404
    q = r['balance']['escurrimiento']
    paso = r['x'][1]-r['x'][0]
    r.update(id=fila['id'], name=fila['name'], p=fila['rain'], q=q, volume=fila['volume'], area=fila['area'], cn=fila['cn'],
             retained=(fila['rain']-q)*fila['area']/1000, source=fila['source'], center=fila['elevation'],
             ls=factor_ls(r['slopes'], r['accum'], paso, r['mask']),
             calculus=r.pop('calculo'), puntos_concentracion=r.pop('puntos'))
    return jsonify(r)

@app.post('/api/simulate')
def simulate():
    if not puede(session.get('role'),'simular'): abort(403)
    try:
        datos = request.get_json()
        nombre = str(datos['name'])[:80]
        automatico = str(datos.get('cn')) == 'auto'
        intensidad, duracion, lado, cn, lat, lon = [75.0 if (k == 'cn' and automatico) else float(datos[k]) for k in ('intensity','duration','side','cn','lat','lon')]
        parcela = next((p for p in listar_registros('parcelas') if str(p['id']) == str(datos.get('parcela_id',''))), None)
        if automatico and parcela is None: raise ValueError('Selecciona una parcela registrada para calcular el CN automático.')
        umbral = float(datos['umbral']) if str(datos.get('umbral') or '').strip() else None      # vacío = automático
        if umbral is not None and not 0 < umbral <= 1e9: raise ValueError('El umbral de concentración debe ser mayor que 0.')
        if datos.get('escenarios'):
            intens_esc = [float(datos[k]) for k in ('int_baja','int_media','int_alta')]
            if not all(0 <= v <= 300 for v in intens_esc) or not intens_esc[0] <= intens_esc[1] <= intens_esc[2]:
                raise ValueError('Las intensidades de los escenarios deben estar entre 0 y 300 mm/h y ordenarse de menor a mayor.')
        umbrales = dict(pend=float(datos.get('u_pend') or 10), acum1=float(datos.get('u_acum1') or 5), acum2=float(datos.get('u_acum2') or 15),
                        ls=[float(datos.get(k) or v) for k, v in (('u_ls1', 1), ('u_ls2', 3), ('u_ls3', 6))])
        if not (umbrales['pend'] >= 0 and 1 <= umbrales['acum1'] <= umbrales['acum2'] and 0 < umbrales['ls'][0] <= umbrales['ls'][1] <= umbrales['ls'][2]):
            raise ValueError('Revisa los umbrales: pendiente ≥ 0, acumulación moderada ≥ 1 y menor o igual que la alta, y erosión LS positiva y creciente.')
        if str(datos.get('elevation','')).strip() == '':
            raise ValueError('La elevación del punto central (m s. n. m.) es obligatoria.')
        referencia = float(datos['elevation'])
        if not (0 <= intensidad <= 300 and 0 < duracion <= 24 and 10 <= lado <= 1000 and 30 <= cn <= 98 and -84 <= lat <= 84 and -180 <= lon <= 180):
            raise ValueError('Revisa los rangos del formulario.')
        if referencia is not None and not -500 <= referencia <= 9000:
            raise ValueError('Elevación de referencia fuera de rango.')
        x, latitudes, longitudes = cuadricula(lat, lon, lado)
        manual = datos.get('source') == 'manual'
        dem = datos.get('source') == 'tiff'
        con_puntos = datos.get('source') == 'puntos'
        n_puntos = 0
        vertices = json.loads(datos.get('polygon') or '[]')
        mascara = mascara_poligono(vertices, latitudes, longitudes) if vertices else [[True]*N for _ in range(N)]
        if not any(map(any,mascara)): raise ValueError('Polígono fuera de la cuadrícula.')
        z = leer_elevaciones(datos.get('grid','')) if manual else None
    except (ValueError, KeyError, TypeError) as error:
        return jsonify(error=str(error) or 'Revisa los datos.'), 400
    if dem:
        try: z = leer_dem(base64.b64decode(datos['tiff']),latitudes,longitudes)
        except Exception as e: return jsonify(error=str(e)),400
    elif con_puntos:
        try: z, n_puntos = interpolar_puntos(listar_registros('puntos'), (lat, lon, referencia), lado, latitudes, longitudes)
        except ValueError as e: return jsonify(error=str(e)),400
    elif not manual:
        try:
            z = obtener_elevaciones(latitudes, longitudes)
        except Exception:
            return jsonify(error='No se pudo consultar Open-Meteo. Reintenta o ingresa una cuadrícula de elevaciones medidas.'), 502
    centro_original = z[N//2][N//2]
    # Una elevación medida en el centro permite ajustar el datum vertical, no inventar relieve.
    ajuste = 0 if con_puntos else referencia - centro_original   # con puntos, el centro ya es un dato de la interpolación
    z = [[v + ajuste for v in fila] for fila in z]
    aviso = (f'La elevación ingresada difiere {abs(ajuste):.0f} m de la fuente de datos; revisa que sea correcta.'
             if abs(ajuste) > 50 else '')
    pendientes, destinos, acumulacion = analizar_terreno(z, lado/(N-1), mascara)
    calculo = analisis_multivariable(z, lado/(N-1), mascara, pendientes)
    detalle_suelo = None
    if automatico:
        validas = [v for fila in pendientes for v in fila if v is not None]
        try: detalle_suelo = calcular_cn(parcela, sum(validas)/len(validas)/100, bool(datos.get('ajustar_pendiente')))
        except ValueError as e: return jsonify(error=str(e)), 400
        cn = detalle_suelo['cn']
    lluvia, q, area, volumen = calcular_escurrimiento(intensidad,duracion,lado,cn)
    if vertices:
        from shapely.geometry import Polygon
        area = Polygon([( (b-lon)*111195*math.cos(math.radians(lat)), (a-lat)*111195) for a,b in vertices]).area
        volumen = q*area/1000
    fc = None if parcela is None or parcela.get('infiltracion') in (None,'') else float(parcela['infiltracion'])
    balance = balance_hidrico(lluvia, cn, duracion, area, fc)
    paso = lado/(N-1)
    umbral_auto = umbral is None
    if umbral_auto:   # 10 % del escurrimiento total del escenario medio (o del evento, si no se comparan escenarios)
        ref = (balance_hidrico(intens_esc[1]*duracion, cn, duracion, area, fc) if datos.get('escenarios') else balance)['volumen']['escurrimiento']
        umbral = max(0.1*ref, 1.0)
    _, _, celdas_conc, area_conc = concentracion(acumulacion, paso, balance['escurrimiento'], umbral, mascara)
    concentr = dict(umbral=umbral, celdas=celdas_conc, area=area_conc, automatico=umbral_auto)
    escenarios = escenarios_lluvia(intens_esc, duracion, cn, area, acumulacion, paso, mascara, umbral, fc) if datos.get('escenarios') else None
    if escenarios: escenarios['umbral_automatico'] = umbral_auto
    fuente = f'Interpolación (spline) de {n_puntos} puntos ingresados' if con_puntos else 'GeoTIFF importado' if dem else 'Cuadrícula ingresada' if manual else 'Open-Meteo / Copernicus DEM'
    riesgo = susceptibilidad(pendientes, acumulacion, mascara, umbrales['pend'], umbrales['acum1'], umbrales['acum2'])
    ls = factor_ls(pendientes, acumulacion, paso, mascara)
    erosion = clasificar(ls, umbrales['ls'])
    puntos = puntos_concentracion(destinos, acumulacion, z, paso, balance['escurrimiento'], mascara, umbrales['acum1'])
    resultado = dict(z=z, slopes=pendientes, flow=destinos, accum=acumulacion, risk=riesgo, x=x, mask=mascara, latitudes=latitudes, longitudes=longitudes, calculo=calculo, balance=balance, suelo=detalle_suelo, escenarios=escenarios, concentracion=concentr, erosion=erosion, umbrales=umbrales, puntos=puntos, parcela_id=parcela['id'] if parcela else None, adjustment=ajuste, warning=aviso)
    guardar_simulacion(nombre,lluvia,duracion,cn,area,volumen,lat,lon,z[N//2][N//2],fuente,resultado,session['user'])
    return jsonify(p=lluvia,q=q,volume=volumen,area=area,retained=(lluvia-q)*area/1000,
                   risk=riesgo, mask=mascara, x=x,z=z,slopes=pendientes,flow=destinos,accum=acumulacion,
                   latitudes=latitudes,longitudes=longitudes,source=fuente,adjustment=ajuste,
                   center=z[N//2][N//2],original_center=centro_original,calculus=calculo,warning=aviso,balance=balance,suelo=detalle_suelo,cn=cn,escenarios=escenarios,concentracion=concentr,erosion=erosion,ls=ls,umbrales=umbrales,puntos_concentracion=puntos)

@app.route('/gestion/<tipo>', methods=['GET','POST'])
def gestion(tipo):
    if tipo not in CAMPOS: abort(404)
    editable=puede(session['role'],'editar:'+tipo)
    error=''
    if request.method=='POST':
        if not editable: abort(403)
        try:
            if request.form.get('accion')=='eliminar': eliminar(tipo,int(request.form['id']))
            elif request.files.get('archivo'):
                import csv, io
                archivo=request.files['archivo']
                if archivo.filename.lower().endswith(('.geojson','.json')):
                    from geojson import filas_desde_geojson
                    datos=filas_desde_geojson(archivo.read().decode('utf-8-sig'),tipo)
                elif archivo.filename.lower().endswith('.xlsx'):
                    from openpyxl import load_workbook
                    filas=iter(load_workbook(archivo,read_only=True,data_only=True).active.values)
                    claves=next(filas); datos=(dict(zip(claves,f)) for f in filas)
                else: datos=csv.DictReader(io.StringIO(archivo.read().decode('utf-8-sig')))
                guardadas=0
                for fila in datos:
                    if all(v in (None,'') for v in fila.values()): continue
                    try: guardar(tipo,fila)
                    except ValueError as e: raise ValueError(f'Se importaron {guardadas} registros; error en el registro {guardadas+1}: {e}')
                    guardadas+=1
            else: guardar(tipo,request.form,request.form.get('id') or None)
            return redirect('/gestion/'+tipo)
        except (ValueError,TypeError,KeyError) as e: error=str(e)
    filas=listar_registros(tipo)
    filtro=request.args.get('fecha','')
    if tipo=='lluvias' and filtro: filas=[f for f in filas if f['inicio'].startswith(filtro)]
    editar=next((f for f in filas if str(f['id'])==request.args.get('editar')), {})
    return render_template('gestion.html',tipo=tipo,campos=CAMPOS[tipo],filas=filas,editar=editar,editable=editable,error=error,cambios=historial(tipo),opciones=OPCIONES.get(tipo,{}))

@app.get('/api/registros/<tipo>')
def registros(tipo):
    if tipo not in CAMPOS: abort(404)
    return jsonify(listar_registros(tipo))

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT',5000)))
