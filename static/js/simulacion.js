const $ = id => document.getElementById(id);
const fmt = n => n.toFixed(2);
const config = {responsive: true};
// Leaflet interpreta las etiquetas como HTML: escapar siempre el texto que escriben los usuarios.
const esc = t => String(t).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
let ultimo = null;
let agregando = false, puntosGuardados = [], capaPuntos = null, capaParcelas = null, capaEstaciones = null, capaResultados = null;

// Consultar las simulaciones guardadas y actualizar la comparación.
async function cargarHistorial() {
    const respuesta = await fetch('/api/history');
    const datos = await respuesta.json();
    $('history').replaceChildren();
    for (const fila of datos) {
        const tr = document.createElement('tr');
        for (const valor of [fila.name, fila.lat == null ? "Anterior (sin ubicación)" : fila.lat + ", " + fila.lon, fila.elevation == null ? "—" : fmt(fila.elevation), fmt(fila.rain), fila.cn, fmt(fila.volume), fila.usuario || '—']) {
            const td = document.createElement('td');
            td.textContent = valor;
            tr.append(td);
        }
        const td=document.createElement('td'); for(const tipo of ['pdf','xlsx']) {const a=document.createElement('a');a.dataset.base='/reporte/'+fila.id+'/'+tipo;a.href=a.dataset.base+'?tema='+$('temaReporte').value;a.textContent=tipo.toUpperCase()+' ';td.append(a);} const ver=document.createElement('button');ver.type='button';ver.textContent='Ver mapas';ver.className='ver';ver.onclick=()=>verSimulacion(fila.id,ver);td.prepend(ver); tr.append(td); $('history').append(tr);
    }
    const recientes = datos.slice(0, 10).reverse();
    Plotly.react('comparison', [{
        type: 'bar',
        x: recientes.map(r => '#' + r.id + ' · ' + r.rain + ' mm'),
        y: recientes.map(r => r.volume),
        marker: {color: '#16765c'}
    }], {margin: {t: 15}, yaxis: {title: 'Escurrimiento (m³)'}}, config);
}

// Mostrar en pantalla los mapas de una simulación guardada (disponible para todos los roles).
async function verSimulacion(id, boton) {
    boton.disabled = true;
    try {
        const r = await fetch('/api/simulacion/' + id);
        const d = await r.json();
        if (!r.ok) throw Error(d.error);
        mostrarResultados(d);
        $('viendo').textContent = 'Mostrando la simulación #' + d.id + ': ' + d.name;
        $('viendo').scrollIntoView({behavior: 'smooth'});
    } catch (e) { alert(e.message); }
    finally { boton.disabled = false; }
}

// Flechas que apuntan en la dirección del gradiente negativo.
function crearFlechas(d) {
    const flechas = [];
    d.flow.forEach((fila,i) => fila.forEach((destino,j) => {
        if (!destino) return;
        const [u,v] = destino;
        flechas.push({x:d.x[v], y:d.x[u], ax:d.x[j], ay:d.x[i],
            xref:'x', yref:'y', axref:'x', ayref:'y', showarrow:true,
            arrowhead:2, arrowcolor:'#164e83', text:''});
    }));
    return flechas;
}

function mostrarResultados(d) {
    Plotly.react('risk',[{type:'heatmap',x:d.x,y:d.x,z:d.risk,zmin:0,zmax:3,colorscale:'YlOrRd'}],{margin:{t:10}},config);
    $('sourceInfo').textContent = d.source + ' · Elevación central: ' + fmt(d.center) + ' m' + (d.adjustment == null ? '' : ' · Ajuste vertical: ' + fmt(d.adjustment) + ' m') + (d.warning ? ' · Aviso: ' + d.warning : '');
    dibujarParcela(d);
    mapaActual = d;
    dibujarEnMapa();
    mostrarBalance(d);
    mostrarEscenarios(d);
    mostrarErosion(d);
    mostrarCalculo(d);
    dibujarContorno(d);
    Plotly.react('accum', [{type:'heatmap', x:d.x, y:d.x, z:d.accum, colorscale:'Blues', colorbar:{title:'Puntos'}}], {margin:{t:10}, yaxis:{scaleanchor:'x'}}, config);
    $('p').textContent = fmt(d.p) + ' mm';
    $('v').textContent = fmt(d.volume) + ' m³';
    $('r').textContent = fmt(d.retained) + ' m³';
    $('details').textContent = 'Área: ' + d.area + ' m² · Lámina escurrida: ' + fmt(d.q) + ' mm';
    const base = {margin: {t: 10, l: 55, r: 25, b: 50}};
    dibujarSuperficie(d);
    Plotly.react('map', [{
        type: 'heatmap', x: d.x, y: d.x, z: d.z, colorscale: 'Earth', colorbar: {title: 'm'}
    }], {...base, annotations: crearFlechas(d), xaxis: {title: 'x (m)'}, yaxis: {title: 'y (m)', scaleanchor: 'x'}}, config);
    Plotly.react('slope', [{
        type: 'heatmap', x: d.x, y: d.x, z: d.slopes, colorscale: 'YlOrRd', colorbar: {title: '%'}
    }], base, config);
}

// Enviar el formulario a Flask sin recargar la página.
$('form').onsubmit = async function(evento) {
    evento.preventDefault();
    $('error').textContent = 'Consultando elevaciones y calculando...';
    const boton = evento.target.querySelector('button[type=submit],button:not([type])');
    boton.disabled = true;
    try {
        const datos = Object.fromEntries(new FormData(evento.target));
        if(datos.source==='tiff'){const f=$('tiff').files[0];if(!f||f.size>15*1024*1024)throw Error('Selecciona un GeoTIFF de hasta 15 MB');datos.tiff=await new Promise((ok,no)=>{const r=new FileReader();r.onload=()=>ok(r.result.split(',')[1]);r.onerror=no;r.readAsDataURL(f);});}
        const respuesta = await fetch('/api/simulate', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(datos)
        });
        const resultado = await respuesta.json();
        if (!respuesta.ok) throw Error(resultado.error);
        mostrarResultados(resultado);
        $('viendo').textContent = '';
        $('error').textContent = '';
        await cargarHistorial();
    } catch (error) {
        $('error').textContent = error.message;
    } finally { boton.disabled = false; }
};
cargarHistorial();

const formulario = $('form');
const campo = nombre => formulario.elements[nombre];
let mapa, parcela, puntos;
if (typeof L !== 'undefined') {
    mapa = L.map('geo').setView([16.75,-93.15], 15);
    const calles = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {maxZoom:19, attribution:'&copy; OpenStreetMap contributors'}).addTo(mapa);
    const satelite = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {maxZoom:19, attribution:'Tiles &copy; Esri'});
    const topografico = L.tileLayer('https://tile.opentopomap.org/{z}/{x}/{y}.png', {maxZoom:19, maxNativeZoom:17, attribution:'&copy; OpenStreetMap contributors, SRTM · &copy; OpenTopoMap (CC-BY-SA)'});
    mapa.createPane('resultados').style.zIndex = 350;      // debajo de parcelas y puntos
    parcela = L.rectangle([[16.75,-93.15],[16.75,-93.15]], {color:'#16765c'}).addTo(mapa);
    puntos = L.layerGroup().addTo(mapa);
    capaPuntos = L.layerGroup().addTo(mapa);
    capaParcelas = L.layerGroup().addTo(mapa);
    capaEstaciones = L.layerGroup().addTo(mapa);
    capaResultados = L.layerGroup().addTo(mapa);
    L.control.layers({'Calles': calles, 'Satélite': satelite, 'Topográfico': topografico}, {'Resultados de la simulación': capaResultados, 'Parcelas registradas': capaParcelas, 'Estaciones meteorológicas': capaEstaciones, 'Puntos de elevación': capaPuntos}, {collapsed: false}).addTo(mapa);
    mapa.on('click', e => { if(agregando){registrarPunto(e.latlng.lat,e.latlng.lng);return;} if(dibujando){vertices.push([e.latlng.lat,e.latlng.lng]); capa.setLatLngs(vertices);return;} campo('lat').value=e.latlng.lat.toFixed(6); campo('lon').value=e.latlng.lng.toFixed(6); campo('elevation').value=''; vistaPrevia(); });
}
function vistaPrevia() {
    if (!mapa) return;
    const lat=Number(campo('lat').value), lon=Number(campo('lon').value), lado=Number(campo('side').value);
    if (Math.abs(lat)>84 || Math.abs(lon)>180 || lado<10 || lado>1000) return;
    const dy=lado/2/111195, dx=dy/Math.cos(lat*Math.PI/180);
    puntos.clearLayers();
    parcela.setBounds([[lat-dy,lon-dx],[lat+dy,lon+dx]]);
    L.circleMarker([lat,lon], {radius:6,color:'#b42318',fillOpacity:.9}).bindTooltip('Punto central').addTo(puntos);
    mapa.fitBounds(parcela.getBounds(), {maxZoom:17});
    contarPuntos();
}
function dibujarParcela(d) {
    if (!mapa) return;
    puntos.clearLayers();
    const a=d.latitudes, b=d.longitudes;
    parcela.setBounds([[a[0],b[0]],[a.at(-1),b.at(-1)]]);
    a.forEach((lat,i)=>b.forEach((lon,j)=>L.circleMarker([lat,lon], {radius:3,color:'#16765c'}).bindTooltip(fmt(d.z[i][j])+' m').addTo(puntos)));
    L.circleMarker([a[Math.floor(a.length/2)],b[Math.floor(b.length/2)]], {radius:6,color:'#b42318',fillOpacity:.9}).bindTooltip('Punto central · ' + fmt(d.center) + ' m').addTo(puntos);
    mapa.fitBounds(parcela.getBounds(), {maxZoom:18});
}
for (const nombre of ['lat','lon','side']) campo(nombre).addEventListener('change',vistaPrevia);
campo('source').addEventListener('change',()=> { $('puntosbox').hidden=campo('source').value!=='puntos'; contarPuntos(); $('manual').hidden=campo('source').value!=='manual'; $('tiffbox').hidden=campo('source').value!=='tiff'; });
$('csv').addEventListener('change',async e=> {if(e.target.files[0]) campo('grid').value=await e.target.files[0].text();});
vistaPrevia();

let dibujando=false, vertices=[], capa=mapa?L.polygon([],{color:'#e28b32'}).addTo(mapa):null;
$('draw').onclick=()=>{dibujando=true;vertices=[];if(capa)capa.setLatLngs([]);};
$('finish').onclick=()=>{if(vertices.length<3)return alert('Selecciona al menos tres puntos');dibujando=false;campo('polygon').value=JSON.stringify(vertices);const lats=vertices.map(v=>v[0]),lons=vertices.map(v=>v[1]);const lat=(Math.max(...lats)+Math.min(...lats))/2,lon=(Math.max(...lons)+Math.min(...lons))/2;campo('lat').value=lat;campo('lon').value=lon;campo('side').value=Math.ceil(Math.max((Math.max(...lats)-Math.min(...lats))*111195,(Math.max(...lons)-Math.min(...lons))*111195*Math.cos(lat*Math.PI/180)))+2;vistaPrevia();};
$('clear').onclick=()=>{dibujando=false;vertices=[];campo('polygon').value='';if(capa)capa.setLatLngs([]);};
// Recuperar datos registrados para reutilizarlos en las simulaciones.
async function cargarRegistros() {
    const parcelas = await (await fetch('/api/registros/parcelas')).json();
    const lluvias = await (await fetch('/api/registros/lluvias')).json();
    dibujarParcelasMapa(parcelas);
    cargarEstaciones().catch(e=>console.error(e));
    for (const p of parcelas) $('parcelaGuardada').add(new Option(p.nombre,p.id));
    for (const r of lluvias) $('lluviaGuardada').add(new Option(r.inicio+' · '+r.mm+' mm · parcela '+r.parcela,r.id));
    $('parcelaGuardada').onchange=()=>{
        const p=parcelas.find(p=>String(p.id)===$('parcelaGuardada').value); campo('parcela_id').value=p?p.id:''; if(!p)return;
        for(const [k,v] of Object.entries({name:p.nombre,lat:p.lat,lon:p.lon,elevation:p.elevacion,side:p.lado,polygon:p.poligono})) campo(k).value=v;
        campo('cn').value='auto';
        if(capa)capa.setLatLngs(p.poligono?JSON.parse(p.poligono):[]);vistaPrevia();
    };
    $('lluviaGuardada').onchange=()=>{
        const r=lluvias.find(r=>String(r.id)===$('lluviaGuardada').value);if(!r)return;
        $('parcelaGuardada').value=r.parcela;$('parcelaGuardada').onchange();campo('intensity').value=r.intensidad;campo('duration').value=r.duracion;
    };
}
cargarRegistros().catch(e=>console.error(e));

// ---------------------------------------------------------------------------
// Elevación sugerida para el punto central
// ---------------------------------------------------------------------------
$('sugerir').onclick = async () => {
    $('sugerencia').textContent = 'Consultando el DEM...';
    try {
        const r = await fetch('/api/elevacion?lat=' + encodeURIComponent(campo('lat').value) + '&lon=' + encodeURIComponent(campo('lon').value));
        const j = await r.json();
        if (!r.ok) throw Error(j.error);
        campo('elevation').value = j.elevation.toFixed(1);
        $('sugerencia').textContent = 'Valor sugerido por Copernicus DEM (resolución ≈ 90 m). Reemplázalo si tienes una medición.';
    } catch (e) { $('sugerencia').textContent = e.message; }
};

// ---------------------------------------------------------------------------
// Cálculo multivariable
// ---------------------------------------------------------------------------
const nc = n => (n === 0 || Math.abs(n) >= 0.01) ? n.toFixed(4) : n.toExponential(2);
const signo = (v, s) => (v < 0 ? ' − ' : ' + ') + nc(Math.abs(v)) + s;
const TIPOS = {minimo: 'mínimo local', maximo: 'máximo local', silla: 'punto silla'};
const NIVELES = ['Bajo', 'Moderado', 'Alto', 'Muy alto'];

function derivadaDireccional() {
    const aj = ultimo && ultimo.calculus && ultimo.calculus.ajuste;
    if (!aj) { $('direccional').textContent = ''; return; }
    const t = Number($('theta').value) * Math.PI / 180;
    const du = aj.gradiente[0] * Math.sin(t) + aj.gradiente[1] * Math.cos(t);   // ∇f · u
    $('direccional').textContent = 'D_u f(0,0) = ∇f · u = ' + nc(du) + ' (' + fmt(du * 100) + ' %): ' +
        (Math.abs(du) < 1e-9 ? 'en esa dirección el terreno es plano (sigue una curva de nivel).' :
         du > 0 ? 'en esa dirección el terreno sube.' : 'en esa dirección el terreno baja.');
}
$('theta').addEventListener('input', derivadaDireccional);

function mostrarCalculo(d) {
    ultimo = d;
    const c = d.calculus, aj = c.ajuste, ig = c.integrales, e = c.extremos;
    const lista = $('calculoLista');
    lista.replaceChildren();
    const li = texto => { const x = document.createElement('li'); x.textContent = texto; lista.append(x); };
    if (aj) {
        const k = aj.coef, [fx, fy] = aj.gradiente, [fxx, fxy, fyy] = aj.hessiano, pc = aj.punto_critico;
        $('ecuacion').textContent = 'f(u, v) ≈ ' + nc(k[0]) + signo(k[1], '·u') + signo(k[2], '·v') + signo(k[3], '·u²') + signo(k[4], '·uv') + signo(k[5], '·v²') +
            '   (u: m al este del centro, v: m al norte; R² = ' + (aj.r2 == null ? '—' : aj.r2.toFixed(3)) + ')';
        li('Gradiente en el centro: ∇f = (' + nc(fx) + ', ' + nc(fy) + '), |∇f| = ' + nc(Math.hypot(fx, fy)) +
           ' → pendiente ' + fmt(aj.pendiente_pct) + ' % (' + fmt(aj.pendiente_grados) + '°).');
        li('Dirección de máximo descenso (−∇f): ' + (aj.azimut_descenso == null ? 'indefinida (gradiente nulo).' : fmt(aj.azimut_descenso) + '° desde el norte, en sentido horario.'));
        li('Hessiano: fxx = ' + nc(fxx) + ', fxy = ' + nc(fxy) + ', fyy = ' + nc(fyy) + '; D = fxx·fyy − fxy² = ' + aj.determinante.toExponential(3) + '.');
        li(pc ? 'Punto crítico (∇f = 0): ' + TIPOS[pc.tipo] + ' en x = ' + fmt(pc.x) + ' m, y = ' + fmt(pc.y) + ' m, z = ' + fmt(pc.z) + ' m ' +
                (pc.dentro ? '(dentro de la parcela).' : '(fuera de la parcela: dentro de ella la superficie ajustada no tiene extremo).')
              : 'Punto crítico: no existe (D ≈ 0); la superficie ajustada es casi un plano inclinado.');
    } else {
        $('ecuacion').textContent = 'No hay suficientes puntos para ajustar f(x, y).';
    }
    li('Área proyectada sobre la cuadrícula ∬ dA = ' + fmt(ig.area_proyectada) + ' m²; área de la superficie ∬ √(1+|∇z|²) dA = ' + fmt(ig.area_superficial) +
       ' m² (' + fmt((ig.area_superficial / ig.area_proyectada - 1) * 100) + ' % mayor por el relieve).');
    li('Elevación media (1/A)∬ z dA = ' + fmt(ig.elevacion_media) + ' m.');
    li('Punto más alto de la cuadrícula: ' + fmt(e.max.z) + ' m en (x = ' + fmt(d.x[e.max.j]) + ', y = ' + fmt(d.x[e.max.i]) + ') m; más bajo: ' +
       fmt(e.min.z) + ' m en (x = ' + fmt(d.x[e.min.j]) + ', y = ' + fmt(d.x[e.min.i]) + ') m.');
    const n = tipo => c.criticos.filter(p => p.tipo === tipo).length;
    li('Puntos críticos de la cuadrícula: ' + n('maximo') + ' máximos, ' + n('minimo') + ' mínimos (depresiones) y ' + n('silla') + ' puntos silla.');
    const cuenta = [0, 0, 0, 0];
    d.risk.forEach(f => f.forEach(v => { if (v !== null) cuenta[v]++; }));
    const total = cuenta.reduce((a, b) => a + b, 0);
    li('Superficie por nivel de susceptibilidad (heurística): ' + NIVELES.map((nombre, i) => nombre + ' ' + fmt(100 * cuenta[i] / total) + ' %').join(', ') + '.');
    derivadaDireccional();
}

function dibujarContorno(d) {
    const aj = d.calculus.ajuste, L = d.x.at(-1);
    const trazas = [{type: 'contour', x: d.x, y: d.x, z: d.z, colorscale: 'Earth', ncontours: 12,
                     contours: {showlabels: true}, colorbar: {title: 'm'}, showlegend: false}];
    const estilos = {maximo: ['triangle-up', '#b42318', 'Máximo local'], minimo: ['triangle-down', '#1d4ed8', 'Mínimo local (depresión)'], silla: ['x', '#111111', 'Punto silla']};
    for (const [tipo, [symbol, color, name]] of Object.entries(estilos)) {
        const pts = d.calculus.criticos.filter(p => p.tipo === tipo);
        if (pts.length) trazas.push({type: 'scatter', mode: 'markers', x: pts.map(p => d.x[p.j]), y: pts.map(p => d.x[p.i]),
                                     marker: {symbol, color, size: 11, line: {color: 'white', width: 1}}, name});
    }
    if (d.puntos_concentracion.length) trazas.push({type: 'scatter', mode: 'markers', name: 'Punto de concentración', x: d.puntos_concentracion.map(p => d.x[p.j]), y: d.puntos_concentracion.map(p => d.x[p.i]),
        marker: {symbol: 'circle-open', size: 18, color: '#c2410c', line: {width: 2}}});
    const flechas = [];
    if (aj) {
        const pc = aj.punto_critico;
        if (pc && pc.dentro) trazas.push({type: 'scatter', mode: 'markers', x: [pc.x], y: [pc.y],
            marker: {symbol: 'star', color: '#f59e0b', size: 14, line: {color: '#000', width: 1}}, name: '∇f = 0 (ajuste)'});
        const g = Math.hypot(...aj.gradiente);
        if (g > 1e-9) {
            const k = 0.2 * L / g, cx = L / 2;
            flechas.push({x: cx - aj.gradiente[0] * k, y: cx - aj.gradiente[1] * k, ax: cx, ay: cx, xref: 'x', yref: 'y', axref: 'x', ayref: 'y',
                          showarrow: true, arrowhead: 3, arrowwidth: 3, arrowcolor: '#111', text: '−∇f'});
        }
    }
    Plotly.react('contour', trazas, {margin: {t: 10, l: 55, r: 25, b: 50}, xaxis: {title: 'x (m)'},
        yaxis: {title: 'y (m)', scaleanchor: 'x'}, annotations: flechas, legend: {orientation: 'h', y: -0.2}}, config);
}

// ---------------------------------------------------------------------------
// Puntos de elevación registrados (tabla /gestion/puntos)
// ---------------------------------------------------------------------------
function marcarPunto(p) {
    if (!capaPuntos) return;
    L.circleMarker([p.lat, p.lon], {radius: 5, color: '#1d4ed8', fillOpacity: .8})
        .bindTooltip(esc((p.nombre || 'Punto') + ' · ' + p.elevacion + ' m')).addTo(capaPuntos);
}

function contarPuntos() {
    const lat = Number(campo('lat').value), lon = Number(campo('lon').value), lado = Number(campo('side').value);
    if (!isFinite(lat) || !isFinite(lon) || !isFinite(lado)) return;
    const k = 111195 * Math.cos(lat * Math.PI / 180), m = 0.6 * lado;
    const n = puntosGuardados.filter(p => {
        const x = (p.lon - lon) * k, y = (p.lat - lat) * 111195;
        return Math.abs(x) <= m && Math.abs(y) <= m && Math.hypot(x, y) >= 1;
    }).length;
    $('puntosInfo').textContent = 'Puntos registrados dentro del terreno: ' + n + ' (además del punto central). Se necesitan al menos 3 puntos en total.';
}

async function cargarPuntos() {
    puntosGuardados = await (await fetch('/api/registros/puntos')).json();
    if (capaPuntos) { capaPuntos.clearLayers(); puntosGuardados.forEach(marcarPunto); }
    contarPuntos();
}

async function registrarPunto(lat, lon) {
    const texto = window.prompt('Elevación del punto (m s. n. m.):');
    if (texto === null) return;
    const elevacion = Number(texto);
    if (!texto.trim() || !Number.isFinite(elevacion)) { alert('Ingresa un número válido.'); return; }
    const datos = new FormData();
    datos.append('nombre', 'Punto ' + (puntosGuardados.length + 1));
    datos.append('lat', lat.toFixed(6)); datos.append('lon', lon.toFixed(6)); datos.append('elevacion', String(elevacion));
    try {
        const r = await fetch('/gestion/puntos', {method: 'POST', body: datos});
        if (!r.ok || !r.redirected) throw Error('No se pudo guardar el punto (¿tu rol puede editar?).');
        await cargarPuntos();
    } catch (e) { alert(e.message); }
}

$('agregarPuntos').onclick = () => {
    agregando = !agregando;
    $('agregarPuntos').textContent = agregando ? 'Terminar de agregar puntos' : 'Agregar puntos en el mapa';
    if (mapa) mapa.getContainer().style.cursor = agregando ? 'crosshair' : '';
};
cargarPuntos().catch(e => console.error(e));

// ---------------------------------------------------------------------------
// Modelo 3D con variable seleccionable, rutas de flujo y puntos notables
// ---------------------------------------------------------------------------
const VARIABLES3D = {
    elevacion: {titulo: 'Elevación (m)', matriz: d => d.z, escala: 'Earth'},
    pendiente: {titulo: 'Pendiente (%)', matriz: d => d.slopes, escala: 'YlOrRd'},
    grados: {titulo: 'Pendiente (°)', matriz: d => d.slopes.map(f => f.map(v => v === null ? null : Math.atan(v / 100) * 180 / Math.PI)), escala: 'YlOrRd'},
    acumulacion: {titulo: 'Acumulación (puntos)', matriz: d => d.accum, escala: 'Blues'},
    riesgo: {titulo: 'Susceptibilidad (0–3)', matriz: d => d.risk, escala: 'YlOrRd', min: 0, max: 3},
    erosion: {titulo: 'Erosión potencial (0–3)', matriz: d => d.erosion, escala: 'YlOrBr', min: 0, max: 3}
};

function dibujarSuperficie(d) {
    const v = VARIABLES3D[$('var3d').value], c = d.calculus, e = c.extremos;
    const dz = 0.03 * ((e.max.z - e.min.z) || 1);            // eleva los símbolos para que no queden bajo la superficie
    const traza = {type: 'surface', x: d.x, y: d.x, z: d.z, surfacecolor: v.matriz(d), colorscale: v.escala, colorbar: {title: v.titulo}};
    if (v.min !== undefined) { traza.cmin = v.min; traza.cmax = v.max; }
    const trazas = [traza];
    const marcas = (name, symbol, color, pts) => {
        if (pts.length) trazas.push({type: 'scatter3d', mode: 'markers', name, x: pts.map(p => d.x[p.j]), y: pts.map(p => d.x[p.i]),
            z: pts.map(p => d.z[p.i][p.j] + dz), marker: {size: 6, symbol, color}});
    };
    marcas('Punto más alto', 'diamond', '#b42318', [e.max]);
    marcas('Punto más bajo', 'diamond', '#1d4ed8', [e.min]);
    marcas('Depresión (mínimo local)', 'x', '#06b6d4', c.criticos.filter(p => p.tipo === 'minimo'));
    if ($('flujo3d').checked) {
        const xs = [], ys = [], zs = [];
        d.flow.forEach((fila, i) => fila.forEach((destino, j) => {
            if (!destino) return;
            const [u, w] = destino;                          // u: fila destino (y), w: columna destino (x)
            xs.push(d.x[j], d.x[w], null); ys.push(d.x[i], d.x[u], null);
            zs.push(d.z[i][j] + dz / 2, d.z[u][w] + dz / 2, null);
        }));
        trazas.push({type: 'scatter3d', mode: 'lines', name: 'Rutas de flujo (D8)', x: xs, y: ys, z: zs, line: {color: '#164e83', width: 4}, hoverinfo: 'skip'});
    }
    Plotly.react('surface', trazas, {margin: {t: 10, l: 0, r: 0, b: 0}, uirevision: 'superficie', legend: {orientation: 'h'},
        scene: {xaxis: {title: 'x (m)'}, yaxis: {title: 'y (m)'}, zaxis: {title: 'Elevación (m)'}}}, config);
}
for (const id of ['var3d', 'flujo3d']) $(id).addEventListener('change', () => { if (ultimo) dibujarSuperficie(ultimo); });

// ---------------------------------------------------------------------------
// Balance de agua: suelo, cobertura e infiltración
// ---------------------------------------------------------------------------
function mostrarBalance(d) {
    const lista = $('balanceLista'), b = d.balance, s = d.suelo;
    lista.replaceChildren();
    const li = texto => { const x = document.createElement('li'); x.textContent = texto; lista.append(x); };
    if (!b) return;
    if (s && s.origen === 'tabla') {
        let t = 'Número de curva: CN = ' + fmt(s.cn) + '. Grupo hidrológico ' + s.grupo + ' (por ' + s.origen_grupo + '), cobertura «' + s.cobertura + '»' +
                (s.condicion ? ', condición ' + s.condicion : '') + ' → CN de tabla ' + s.cn_tabla;
        if (s.ajuste_practica) t += '; práctica «' + s.practica + '» (' + s.ajuste_practica + ') → ' + s.cn_base;
        if (s.ajuste_pendiente) t += '; ajuste por pendiente media de ' + fmt(100 * s.pendiente_media) + ' % → ' + fmt(s.cn);
        li(t + '.');
    } else if (s) {
        li('Número de curva: CN = ' + fmt(s.cn) + ' (registrado en la parcela).');
    } else {
        li('Número de curva: CN = ' + fmt(d.cn) + ' (opción elegida en el formulario).');
    }
    li('Retención máxima S = ' + fmt(b.retencion_maxima) + ' mm; pérdidas iniciales Ia = 0.2·S = ' + fmt(b.abstraccion_inicial) + ' mm (' + fmt(b.abstraccion_usada) + ' mm aplicados a esta lluvia).');
    li('Lluvia P = ' + fmt(d.p) + ' mm = Ia ' + fmt(b.abstraccion_usada) + ' + infiltración posterior F ' + fmt(b.infiltracion_posterior) + ' + escurrimiento Q ' + fmt(b.escurrimiento) + ' mm.');
    li('Volúmenes sobre ' + fmt(d.area) + ' m²: escurrimiento ' + fmt(b.volumen.escurrimiento) + ' m³, infiltración posterior ' + fmt(b.volumen.infiltracion) +
       ' m³, pérdidas iniciales ' + fmt(b.volumen.abstraccion) + ' m³.');
    if (d.concentracion) li('Concentración de flujo: ' + d.concentracion.celdas + ' celdas (≈ ' + fmt(d.concentracion.area) + ' m²) transportan más de ' + fmt(d.concentracion.umbral) + ' m³ de escurrimiento en este evento.');
    if (b.capacidad !== undefined) {
        li('Capacidad de infiltración registrada × duración = ' + fmt(b.capacidad) + ' mm. ' + (b.excede_capacidad
            ? 'Aviso: la infiltración posterior estimada (' + fmt(b.infiltracion_posterior) + ' mm) supera esa capacidad; el escurrimiento real podría ser mayor que Q.'
            : 'La infiltración posterior estimada no supera esa capacidad.'));
    } else {
        li('No hay infiltración registrada para comparar con la capacidad del suelo.');
    }
}

// ---------------------------------------------------------------------------
// Comparación de escenarios de lluvia (baja, media, alta)
// ---------------------------------------------------------------------------
$('escenarios').addEventListener('change', () => { $('escbox').hidden = !$('escenarios').checked; });

function mostrarEscenarios(d) {
    const e = d.escenarios;
    $('escCard').hidden = !e;
    if (!e) return;
    const cuerpo = $('escTabla');
    cuerpo.replaceChildren();
    for (const s of e.lista) {
        const tr = document.createElement('tr');
        for (const v of [s.nombre, fmt(s.intensidad), fmt(s.lluvia), fmt(s.escurrimiento), fmt(s.infiltracion), fmt(s.volumen_escurrido), fmt(s.volumen_infiltrado),
                         s.celdas + ' (' + fmt(100 * s.celdas / e.celdas_total) + ' %)']) {
            const td = document.createElement('td'); td.textContent = v; tr.append(td);
        }
        cuerpo.append(tr);
    }
    const nombres = e.lista.map(s => s.nombre + ' · ' + s.intensidad + ' mm/h');
    Plotly.react('escGrafica', [
        {type: 'bar', name: 'Pérdidas iniciales (Ia)', x: nombres, y: e.lista.map(s => s.abstraccion), marker: {color: '#c9d8d0'}},
        {type: 'bar', name: 'Infiltración posterior (F)', x: nombres, y: e.lista.map(s => s.infiltracion), marker: {color: '#6bb6a0'}},
        {type: 'bar', name: 'Escurrimiento (Q)', x: nombres, y: e.lista.map(s => s.escurrimiento), marker: {color: '#16765c'}}
    ], {barmode: 'stack', margin: {t: 10}, yaxis: {title: 'Lámina (mm); el total es la lluvia'}, legend: {orientation: 'h'}}, config);
    const paso = ['#eef3ef', '#fde68a', '#fb923c', '#b91c1c'];
    Plotly.react('escMapa', [{type: 'heatmap', x: d.x, y: d.x, z: e.primera, zmin: 0, zmax: 3,
        colorscale: paso.flatMap((c, i) => [[i / 4, c], [(i + 1) / 4, c]]),
        colorbar: {tickvals: [0.375, 1.125, 1.875, 2.625], ticktext: ['Nunca', 'Desde baja', 'Desde media', 'Solo alta']}}],
        {margin: {t: 10}, xaxis: {title: 'x (m)'}, yaxis: {title: 'y (m)', scaleanchor: 'x'}}, config);
    $('escNota').textContent = 'El mapa muestra desde qué lluvia cada celda concentra flujo (más de ' + fmt(e.umbral) + ' m³ de escurrimiento acumulado' + (e.umbral_automatico ? '; umbral automático = 10 % del escurrimiento total del escenario medio' : '') + '). ' +
        'Las rutas D8 dependen solo del terreno y no cambian con la lluvia; lo que crece con la lluvia es la red de celdas que concentran flujo suficiente para formar cauces. Duración: ' + e.duracion + ' h.';
}

// ---------------------------------------------------------------------------
// Potencial de erosión y zonas que requieren atención (RF-08.4 a 08.10)
// ---------------------------------------------------------------------------
const NIVELES_EROSION = ['Bajo', 'Moderado', 'Alto', 'Muy alto'];

function mostrarErosion(d) {
    const colores = ['#f3efe0', '#f4d58d', '#e07a3f', '#7f1d1d'];
    Plotly.react('erosion', [{type: 'heatmap', x: d.x, y: d.x, z: d.erosion, zmin: 0, zmax: 3,
        text: d.ls.map(f => f.map(v => v === null ? '' : 'LS = ' + v.toFixed(2))), hovertemplate: 'x %{x:.0f} m, y %{y:.0f} m<br>%{text}<extra></extra>',
        colorscale: colores.flatMap((c, i) => [[i / 4, c], [(i + 1) / 4, c]]),
        colorbar: {tickvals: [0.375, 1.125, 1.875, 2.625], ticktext: NIVELES_EROSION}}],
        {margin: {t: 10}, xaxis: {title: 'x (m)'}, yaxis: {title: 'y (m)', scaleanchor: 'x'}}, config);
    const lista = $('zonasLista');
    lista.replaceChildren();
    const li = texto => { const x = document.createElement('li'); x.textContent = texto; lista.append(x); };
    const resumen = (nombre, matriz) => {
        const cuenta = [0, 0, 0, 0];
        matriz.forEach(f => f.forEach(v => { if (v !== null) cuenta[v]++; }));
        const total = cuenta.reduce((a, b) => a + b, 0);
        li(nombre + ': ' + NIVELES_EROSION.map((n, i) => n + ' ' + fmt(100 * cuenta[i] / total) + ' % (≈ ' + fmt(d.area * cuenta[i] / total) + ' m²)').join(', ') + '.');
        return cuenta[2] + cuenta[3];
    };
    const altosS = resumen('Susceptibilidad', d.risk), altosE = resumen('Erosión potencial', d.erosion);
    li('Requieren atención: ' + altosS + ' celdas con susceptibilidad alta o muy alta y ' + altosE + ' con erosión potencial alta o muy alta.');
    const u = d.umbrales;
    li('Umbrales usados: pendiente fuerte ≥ ' + u.pend + ' %, acumulación ≥ ' + u.acum1 + ' y ≥ ' + u.acum2 + ' celdas, LS ≥ ' + u.ls.join(', ') + '.');
    if (d.puntos_concentracion.length) {
        for (const p of d.puntos_concentracion.slice(0, 5)) {
            li((p.tipo === 'salida' ? 'Salida por el borde' : 'Depresión') + ' en (x = ' + fmt(d.x[p.j]) + ', y = ' + fmt(d.x[p.i]) + ') m, z = ' + fmt(p.z) + ' m: ' +
               p.acumulacion + ' celdas aportantes, ≈ ' + fmt(p.volumen) + ' m³ de escurrimiento.');
        }
    } else {
        li('No hay puntos de concentración con acumulación ≥ ' + u.acum1 + ' celdas.');
    }
}

// Reportes por tema: el enlace de cada simulación usa el tema elegido.
$('temaReporte').addEventListener('change', () => document.querySelectorAll('#history a').forEach(a => { a.href = a.dataset.base + '?tema=' + $('temaReporte').value; }));

// ---------------------------------------------------------------------------
// Parcelas y estaciones en el mapa; guardar el polígono dibujado como parcela
// ---------------------------------------------------------------------------
function contornoParcela(p) {
    if (p.poligono) {
        try { const v = JSON.parse(p.poligono); if (Array.isArray(v) && v.length >= 3) return v; } catch (e) {}
    }
    const lat = Number(p.lat), lon = Number(p.lon), dy = Number(p.lado) / 2 / 111195, dx = dy / Math.cos(lat * Math.PI / 180);
    return [[lat - dy, lon - dx], [lat - dy, lon + dx], [lat + dy, lon + dx], [lat + dy, lon - dx]];
}

function seleccionarParcela(id) {
    const s = $('parcelaGuardada');
    s.value = String(id);
    if (s.onchange) s.onchange();
}

function dibujarParcelasMapa(parcelas) {
    if (!capaParcelas) return;
    capaParcelas.clearLayers();
    for (const p of parcelas) {
        const poli = L.polygon(contornoParcela(p), {color: '#0d9488', weight: 2, dashArray: '5 4', fillOpacity: .12});
        poli.bindTooltip(esc(p.nombre + (p.area ? ' · ' + Number(p.area).toFixed(0) + ' m²' : '')));
        poli.on('click', ev => { if (agregando || dibujando) return; L.DomEvent.stopPropagation(ev); seleccionarParcela(p.id); });
        poli.addTo(capaParcelas);
    }
}

async function cargarEstaciones() {
    if (!capaEstaciones) return;
    const estaciones = await (await fetch('/api/registros/estaciones')).json();
    capaEstaciones.clearLayers();
    for (const e of estaciones) L.circleMarker([e.lat, e.lon], {radius: 6, color: '#7c3aed', fillOpacity: .85}).bindTooltip(esc('Estación: ' + e.nombre)).addTo(capaEstaciones);
}

const botonGuardarPoligono = $('guardarPoligono');
if (botonGuardarPoligono) botonGuardarPoligono.onclick = () => {
    let contorno = [];
    try { contorno = JSON.parse(campo('polygon').value || '[]'); } catch (e) {}
    if (!Array.isArray(contorno) || contorno.length < 3) { alert('Dibuja un polígono (mínimo 3 puntos) y pulsa «Finalizar polígono».'); return; }
    sessionStorage.setItem('agroflow_prellenado', JSON.stringify({nombre: campo('name').value, lat: campo('lat').value, lon: campo('lon').value,
        elevacion: campo('elevation').value, lado: campo('side').value, poligono: campo('polygon').value}));
    window.location.href = '/gestion/parcelas?prellenar=1';
};

// ---------------------------------------------------------------------------
// Resultados sobre el mapa geográfico (calles, satélite o topográfico) (RF-07.8)
// ---------------------------------------------------------------------------
var mapaActual = null;
const CAPAS_MAPA = {
    riesgo: {nombre: 'Susceptibilidad', matriz: d => d.risk, clases: true, colores: ['#fef9c3', '#fde047', '#fb923c', '#b91c1c']},
    erosion: {nombre: 'Erosión potencial', matriz: d => d.erosion, clases: true, colores: ['#f3efe0', '#f4d58d', '#e07a3f', '#7f1d1d']},
    volumen: {nombre: 'Escurrimiento que pasa por la celda', unidad: 'm³', colores: ['#eff6ff', '#93c5fd', '#3b82f6', '#1e3a8a'],
              matriz: d => d.accum.map((f, i) => f.map((v, j) => d.mask[i][j] ? v * (d.x[1] - d.x[0]) ** 2 * d.balance.escurrimiento / 1000 : null))},
    acumulacion: {nombre: 'Acumulación de flujo', unidad: 'celdas', colores: ['#eff6ff', '#93c5fd', '#3b82f6', '#1e3a8a'],
                  matriz: d => d.accum.map((f, i) => f.map((v, j) => d.mask[i][j] ? v : null))},
    pendiente: {nombre: 'Pendiente', unidad: '%', colores: ['#fef9c3', '#fdba74', '#ea580c', '#7f1d1d'], matriz: d => d.slopes}
};

function dibujarEnMapa() {
    const d = mapaActual, leyenda = $('leyendaMapa');
    if (!capaResultados || !d) return;
    capaResultados.clearLayers();
    leyenda.replaceChildren();
    const capa = CAPAS_MAPA[$('varMapa').value], a = d.latitudes, b = d.longitudes, n = a.length;
    if (capa) {
        const m = capa.matriz(d);
        const max = Math.max(...m.flat().filter(v => v !== null)) || 1;
        const color = v => capa.colores[capa.clases ? v : Math.min(3, Math.floor(4 * v / max))];
        const medioLat = (a[1] - a[0]) / 2, medioLon = (b[1] - b[0]) / 2;
        for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) {
            const v = m[i][j];
            if (v === null) continue;
            const texto = capa.nombre + ': ' + (capa.clases ? NIVELES[v] : fmt(v) + ' ' + capa.unidad);
            // Cada celda se centra en su punto y se recorta al borde del terreno.
            L.rectangle([[Math.max(a[0], a[i] - medioLat), Math.max(b[0], b[j] - medioLon)],
                         [Math.min(a[n - 1], a[i] + medioLat), Math.min(b[n - 1], b[j] + medioLon)]],
                        {pane: 'resultados', stroke: false, fillColor: color(v), fillOpacity: .6}).bindTooltip(texto).addTo(capaResultados);
        }
        capa.colores.forEach((c, k) => {
            const item = document.createElement('span'), muestra = document.createElement('i');
            muestra.style.background = c;
            item.append(muestra, capa.clases ? NIVELES[k] : fmt(max * k / 4) + '–' + fmt(max * (k + 1) / 4) + ' ' + capa.unidad);
            leyenda.append(item);
        });
    }
    if ($('rutasMapa').checked) {
        d.flow.forEach((fila, i) => fila.forEach((destino, j) => {
            if (!destino) return;
            const [u, w] = destino;
            L.polyline([[a[i], b[j]], [a[u], b[w]]], {pane: 'resultados', color: '#06b6d4', weight: 2 + Math.min(4, d.accum[i][j] / 5), interactive: false}).addTo(capaResultados);
            // Punta de flecha: punto en el extremo de salida de cada tramo.
            L.circleMarker([a[i] + .7 * (a[u] - a[i]), b[j] + .7 * (b[w] - b[j])], {pane: 'resultados', radius: 2.5, color: '#083344', fillOpacity: 1, interactive: false}).addTo(capaResultados);
        }));
    }
}
for (const id of ['varMapa', 'rutasMapa']) $(id).addEventListener('change', dibujarEnMapa);
