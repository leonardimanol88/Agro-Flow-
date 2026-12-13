"""Copia consistente de SQLite; una por día con actividad y comando manual."""
from pathlib import Path
from datetime import date
import sqlite3
from contextlib import closing
from base_datos import DB

def respaldar():
    carpeta=Path('respaldos'); carpeta.mkdir(exist_ok=True)
    destino=carpeta / (str(date.today())+'.db')
    if not destino.exists() and Path(DB).exists():
        temporal=destino.with_suffix('.tmp')
        with closing(sqlite3.connect(DB)) as origen, closing(sqlite3.connect(temporal)) as copia: origen.backup(copia)
        temporal.replace(destino)
    return destino

if __name__=='__main__': print(respaldar())
