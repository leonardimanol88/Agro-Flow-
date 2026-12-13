import os
import json
import sqlite3
from contextlib import closing

DB = os.environ.get('DB_PATH', 'agroflow.db')


def conectar():
    conexion = sqlite3.connect(DB)
    conexion.row_factory = sqlite3.Row
    conexion.execute('''CREATE TABLE IF NOT EXISTS simulations (
        id INTEGER PRIMARY KEY, name TEXT, rain REAL, duration REAL,
        cn REAL, area REAL, volume REAL, created TEXT DEFAULT CURRENT_TIMESTAMP
    )''')
    columnas = {fila[1] for fila in conexion.execute("PRAGMA table_info(simulations)")}
    for nombre, tipo in [("lat", "REAL"), ("lon", "REAL"), ("elevation", "REAL"), ("source", "TEXT"), ("resultados", "TEXT"), ("usuario", "TEXT")]:
        if nombre not in columnas:
            conexion.execute(f"ALTER TABLE simulations ADD COLUMN {nombre} {tipo}")
    conexion.commit()
    return conexion


def consultar_historial():
    with closing(conectar()) as conexion:
        filas = conexion.execute('SELECT * FROM simulations ORDER BY id DESC LIMIT 30')
        return [{k:v for k,v in dict(fila).items() if k != "resultados"} for fila in filas]


def guardar_simulacion(nombre, lluvia, duracion, cn, area, volumen, lat, lon, elevation, source, resultados=None, usuario=None):
    with closing(conectar()) as conexion:
        conexion.execute('''INSERT INTO simulations(name,rain,duration,cn,area,volume,lat,lon,elevation,source,resultados,usuario)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)''', (nombre, lluvia, duracion, cn, area, volumen, lat, lon, elevation, source, json.dumps(resultados), usuario))
        conexion.commit()
