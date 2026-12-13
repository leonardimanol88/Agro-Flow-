# AgroFlow – versión geográfica

Aplicación educativa Flask, SQLite, Leaflet y Plotly. Conserva el estilo verde y las simulaciones SCS-CN.

## Ejecutar

```bash
python -m pip install -r requirements.txt
python app.py
```

## Uso

El punto central (latitud, longitud y elevación en m s. n. m., las tres obligatorias) es el origen del modelo: el terreno se genera alrededor de él. Escribir los valores o hacer clic en el mapa; el botón «Sugerir elevación desde el DEM» propone una elevación que se puede reemplazar por una medida. Indicar lado (m), lluvia y CN. El sistema consulta 81 elevaciones de Open-Meteo (Copernicus DEM, resolución nominal aproximada de 90 m), en dos lotes. Requiere internet; si falla, no inventa datos. Para terrenos pequeños puede devolver alturas repetidas. Para datos propios, elegir cuadrícula medida y cargar CSV sin encabezado de 9 filas por 9 columnas, sur a norte y oeste a este, con separación uniforme lado/8. La elevación del punto central ancla toda la cuadrícula: se suma una constante a todas las alturas para que el centro valga lo ingresado; no modifica pendientes. Si la diferencia con la fuente supera 50 m se muestra un aviso. Las coordenadas iniciales son un ejemplo de ubicación, no una parcela verificada.

El gradiente se aproxima por diferencias finitas. D8 selecciona el vecino con mayor descenso por metro; la acumulación cuenta puntos contribuyentes, no volumen ni profundidad. Las zonas planas no tienen dirección definida; no se modelan aportes externos. SCS-CN estima escurrimiento total, no una simulación hidráulica distribuida. Agua no escurrida no equivale necesariamente a infiltración.

## Archivos
- app.py: rutas y validación.
- geografia.py: coordenadas, consulta DEM y CSV.
- calculos.py: SCS-CN, gradiente, D8 y acumulación.
- base_datos.py: historial SQLite, migración de columnas antiguas.
- templates y static: interfaz.

## Alcance
Atiende la observación geográfica: ubicación, elevación, parcela cuadrada en mapa, modelo 3D basado en datos, pendientes, dirección y acumulación. No implementa todos los RF del documento: polígonos arbitrarios, CRUD de parcelas independiente, importación GeoTIFF/Excel, usuarios y roles, reportes PDF/Excel, ni evaluación validada de inundación/erosión. Los mapas y gráficas requieren acceso a CDN y teselas OSM. No usar para decisiones agrícolas sin validación.

## Ampliación
Instalar requirements.txt (Python 3.10+ recomendado). Ejecutar `python crear_admin.py` una vez, luego `python app.py`. En producción establecer SECRET_KEY persistente y HTTPS. Los permisos por rol están en `permisos.py` y se muestran en la pantalla de usuarios: el administrador gestiona usuarios; el técnico registra parcelas, estaciones, lluvias y puntos; el analista ejecuta simulaciones y registra puntos; productor y consulta solo consultan resultados y reportes. No hay aislamiento por propietario. No usar datos privados.
GeoTIFF: raster de elevaciones en metros, con CRS y cobertura de toda la cuadrícula, máximo 15 MB. El polígono se dibuja con clics; la cuadrícula de 9x9 aproxima el flujo interior. Los reportes PDF y Excel contienen indicadores tabulares. El índice de susceptibilidad es heurístico, no predice inundaciones. No se modelan caudales externos ni profundidad. Pendientes por diferencias finitas. Pendientes y acumulación no sustituyen un estudio profesional.
Pendientes de la especificación: CRUD persistente de parcelas, importación de coordenadas y lluvia Excel, estaciones y series meteorológicas, características detalladas del suelo, edición de roles, respaldos automáticos, mapas dentro de reportes y simulación hidrológica distribuida. 

## Ampliación de gestión
Instalar `python -m pip install -r requirements.txt`. GeoTIFF es opcional: `python -m pip install -r requirements-dem.txt` (preferentemente Python 3.12 en un entorno virtual). Si Windows bloquea Rasterio, usar DEM en línea o CSV; no desactivar controles de seguridad. Crear administrador con `python crear_admin.py` y ejecutar `python app.py`.

En el menú se pueden registrar, editar, eliminar e importar parcelas, estaciones y lluvias. Los encabezados de importación aparecen en cada formulario. Las lluvias se filtran por fecha y se pueden cargar en el simulador junto con las parcelas. Los datos agrícolas son descriptivos; el CN elegido representa de forma simplificada suelo y cobertura. No se calcula infiltración física separada del resto de pérdidas. Los reportes nuevos incluyen matrices y mapas esquemáticos; los antiguos no tienen matrices guardadas. El respaldo diario se realiza al primer acceso autenticado del día; para respaldos sin visitas, programar `python respaldos.py` con cron o el programador de tareas. Conservar las copias fuera del servidor para recuperación real. Configurar SECRET_KEY estable y HTTPS antes de exposición pública.

## Prueba sin conexión a elevaciones
Seleccionar cuadrícula manual y cargar `ejemplos/elevaciones_sinteticas.csv`. Es un ejemplo artificial de prueba, no datos medidos. Para análisis real usar DEM en línea, GeoTIFF o datos medidos. 

## Límites de cobertura
RF01: registros, importación tabular, mapa y polígonos; no importación vectorial GIS general. RF02: DEM y superficie muestreada 9x9. RF03: registro e historial de propiedades. RF04: estaciones y eventos manuales/importados, filtros; sin conexión automática a estaciones. RF05–08: D8 y gradientes, acumulación y susceptibilidad heurística; sin modelación hidráulica, aportes exteriores ni estimación validada de inundación. RF09: historial y comparación de volúmenes; no comparación espacial completa. RF10: PDF y Excel con mapas esquemáticos y matrices. RF11: roles básicos, hash y respaldo diario con actividad; sin aislamiento por propietario, auditoría integral ni seguridad de producción. No constituye cumplimiento integral de todos los subrequisitos.

## Puntos de elevación e interpolación
En el menú «Puntos de elevación» (`/gestion/puntos`) se registran, editan, eliminan e importan (CSV o Excel con encabezados `nombre, lat, lon, elevacion, descripcion`) puntos con latitud, longitud y elevación. Se muestran en el mapa del simulador y, con la fuente «Puntos registrados (interpolación)», la superficie del terreno se genera a partir del punto central y de los puntos que caen dentro del cuadrado (con 20 % de margen): mínimo 3 puntos no alineados y máximo 120. Se interpola con un spline de placa delgada (`interpolar_puntos` en `geografia.py`), que pasa exactamente por los puntos y no crea picos artificiales. Entre puntos lejanos y hacia los bordes la superficie es una estimación: más puntos dan un modelo más fiel. Ejemplo sintético: importar `ejemplos/puntos_ejemplo.csv` (centro 16.75, -93.15, elevación 500, lado 800).

## Cálculo multivariable (relación con el código)
Superficie del terreno z = f(x, y) con x al este y y al norte (m). `calculos.py`:
- Derivadas parciales y gradiente: diferencias finitas por punto (`analizar_terreno`) y analíticas sobre el ajuste cuadrático (`ajustar_superficie`). La pendiente es 100·|∇z|; el descenso máximo va en la dirección −∇z.
- Derivada direccional: D_u f = ∇f · u, calculada en la interfaz para el ángulo elegido.
- Curvas de nivel: perpendiculares a ∇z (gráfica de contornos).
- Hessiano y criterio de la segunda derivada: D = fxx·fyy − fxy²; D > 0 con fxx > 0 es mínimo, D > 0 con fxx < 0 es máximo, D < 0 es punto silla. Los mínimos son depresiones donde puede acumularse agua. Además `puntos_criticos` los detecta directamente en la cuadrícula.
- Integrales dobles (regla del trapecio en 2D, `integrales_dobles`): área proyectada ∬ dA, área de la superficie ∬ √(1+|∇z|²) dA y elevación media (1/A)∬ z dA. El volumen escurrido es V = ∬ q dA con q = lámina SCS-CN constante, es decir q·A.
Limitación: el ajuste cuadrático es una aproximación global; su R² indica qué tan bien describe el relieve real.
Ejemplos de prueba sin conexión en `ejemplos/`: `elevaciones_cuenca.csv` (mínimo), `elevaciones_silla.csv` (punto silla) y `elevaciones_sinteticas.csv` (plano inclinado).

## Usuarios
El administrador crea usuarios, cambia roles, restablece contraseñas y elimina usuarios (no su propia cuenta ni al último administrador). Cada usuario cambia su contraseña en «Mi cuenta». Cada simulación guarda quién la ejecutó y se muestra en el historial y en los reportes (las anteriores aparecen sin usuario). Pendiente: límite de intentos de acceso y aislamiento de terrenos por propietario.

## Modelo 3D
El selector permite pintar la superficie con elevación, pendiente (% o °), acumulación o susceptibilidad, y superponer las rutas de flujo D8. Se marcan el punto más alto, el más bajo y las depresiones.

## Susceptibilidad, erosión y zonas de atención (RF-08)
Los umbrales son configurables en «Umbrales de susceptibilidad y erosión». Susceptibilidad (0–3) = pendiente ≥ umbral + acumulación ≥ umbral moderado + acumulación ≥ umbral alto. El potencial de erosión usa el factor topográfico LS de Moore y Burch, LS = (As/22.13)^0.4 · (sen β/0.0896)^1.3, con As = celdas aportantes · paso (m²/m) y β la pendiente calculada con el gradiente (`factor_ls`); se clasifica en bajo, moderado, alto y muy alto con tres umbrales de LS. Es un índice relativo (no estima t/ha) y, con celdas grandes, sobrestima As. Los puntos de concentración (`puntos_concentracion`) son celdas sin vecino más bajo con acumulación apreciable: depresiones interiores o salidas por el borde. Con ellos y los porcentajes por nivel se arma la lista de zonas que requieren atención, que también va en el reporte. Pendiente: parcelas afectadas por terrenos vecinos (RF-08.9).

## Escenarios de lluvia (RF-09.3 a 09.7)
Con «Comparar escenarios» se simulan lluvias baja, media y alta (intensidades configurables, misma duración y mismo CN). Se muestran tabla, gráfica de P = Ia + F + Q y un mapa con la primera lluvia que hace que cada celda concentre flujo. Una celda concentra flujo si el escurrimiento acumulado que pasa por ella, V = celdas aportantes · paso² · Q/1000, supera el umbral en m³. Si se deja vacío, el umbral es automático (10 % del escurrimiento total del escenario medio, así no depende del tamaño del terreno); también se puede fijar a mano. Las rutas D8 no cambian con la lluvia; sí cambia la red de celdas con flujo suficiente para formar cauces. Los escenarios no se guardan por separado en el historial: se incluyen en el reporte de la simulación principal.

## Suelo, cobertura e infiltración (RF-06.4 a 06.6)
En «Parcelas» se eligen de listas: textura (arenoso, franco, limoso, arcilloso), cobertura (suelo desnudo, cultivo en hileras, cereales, leguminosas o pradera en rotación, pastizal, pradera, bosque, caminos), condición hidrológica (mala, regular, buena) y práctica (ninguna, labranza de conservación, curvas de nivel, terrazas). Una parcela ya no necesita CN: basta cobertura y textura (o infiltración medida).
En el simulador, al elegir una parcela registrada el CN pasa a «Automático» (`calcular_cn` en `calculos.py`):
1. Grupo hidrológico A–D: por infiltración final medida (mm/h; manda si existe) o, si no, por textura (arenoso A, franco B, limoso C, arcilloso D).
2. CN de tabla según cobertura, condición y grupo (valores de referencia simplificados de las tablas SCS/NRCS TR-55; verificar con la tabla oficial para un estudio real).
3. Ajuste por práctica de conservación en cultivos (curvas de nivel −3, terrazas −6, labranza de conservación −2; son valores educativos simplificados).
4. Ajuste opcional por pendiente media (Sharpley–Williams), que usa la pendiente |∇z| calculada del terreno.
`balance_hidrico` reparte la lluvia: P = Ia + F + Q (pérdidas iniciales, infiltración posterior al inicio del escurrimiento y escurrimiento directo) y la compara con la capacidad de infiltración registrada × duración. Con parcelas antiguas que solo traen CN se usa ese CN. Limitaciones: el modelo SCS-CN no separa intercepción, depresiones e infiltración inicial (todo está en Ia), y el aviso de capacidad aparece con frecuencia porque la infiltración que supone el CN suele ser mayor que una tasa final medida.

## Parcelas, estaciones y GeoJSON (RF-01.3 a 01.5)
- El mapa del simulador muestra las parcelas registradas (con su polígono, o un cuadrado de lado × lado si no lo tienen), las estaciones y los puntos de elevación; el control del mapa permite ocultarlos. Un clic en una parcela la selecciona en el simulador.
- Con el polígono dibujado y finalizado, «Guardar polígono como parcela» abre el formulario de parcelas con nombre, centro, elevación, lado y polígono ya llenos (la superficie se calcula al guardar); falta indicar suelo y cobertura (o el CN). Solo aparece a roles que pueden registrar parcelas.
- Importación GeoJSON (RFC 7946, WGS 84) desde puntos de elevación, estaciones y parcelas (`geojson.py`): Point o MultiPoint; Polygon o MultiPolygon (contorno exterior). La elevación de un punto es la tercera coordenada o la propiedad `elevacion`; la de una parcela es la propiedad `elevacion` o el promedio de las terceras coordenadas. Si falta, se rechaza el elemento y se indica cuál: no se inventa. Ejemplos en `ejemplos/*.geojson`.

## Reportes por tema (RF-10)
En el historial, el selector de la columna «Reportes» elige el tema y los enlaces PDF y XLSX de cada simulación lo usan: resumen general, topografía (RF-10.1), pendientes y elevaciones (10.2), precipitación (10.3), dirección y acumulación del flujo (10.4), volumen de escurrimiento (10.5), zonas susceptibles a inundación y erosión (10.6) o todos los temas. Cada reporte incluye tablas, estadísticas, gráficas y mapas (10.7) y distingue datos ingresados de resultados estimados. La lógica está en `reportes.py`: cada tema arma bloques (título, texto, tabla, mapa, matriz, barras) que se dibujan igual en PDF y en Excel (en Excel las gráficas son nativas y los mapas son matrices coloreadas). El reporte de precipitación usa la serie de lluvias registrada de la parcela elegida al simular. Las simulaciones anteriores a esta versión no guardaron todos los datos y los temas que los necesitan lo indican.
