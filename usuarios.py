import sqlite3, os
from werkzeug.security import generate_password_hash, check_password_hash
from contextlib import closing
DB = os.environ.get('DB_PATH','agroflow.db')

def conexion():
    c = sqlite3.connect(DB); c.row_factory = sqlite3.Row
    c.execute('CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE, password TEXT, role TEXT)')
    return c

def registrar(nombre, clave, rol='consulta'):
    if not 3 <= len(nombre) <= 60 or len(clave)<8: raise ValueError('Usuario de 3 a 60 caracteres y contraseña de al menos 8.')
    if rol not in ('admin','tecnico','analista','productor','consulta'): raise ValueError('Rol inválido.')
    with closing(conexion()) as c:
        c.execute('INSERT INTO users(username,password,role) VALUES(?,?,?)',(nombre,generate_password_hash(clave),rol)); c.commit()

def autenticar(nombre, clave):
    with closing(conexion()) as c:
        u=c.execute('SELECT * FROM users WHERE username=?',(nombre,)).fetchone()
        return dict(u) if u and check_password_hash(u['password'],clave) else None

def listar():
    with closing(conexion()) as c: return [dict(u) for u in c.execute('SELECT id,username,role FROM users')]

def cambiar_rol(identificador, rol, actor):
    if rol not in ('admin','tecnico','analista','productor','consulta'): raise ValueError('Rol inválido')
    with closing(conexion()) as c:
        u=c.execute('SELECT * FROM users WHERE id=?',(identificador,)).fetchone()
        if not u or u['username']==actor: raise ValueError('No puedes cambiar tu propio rol')
        c.execute('UPDATE users SET role=? WHERE id=?',(rol,identificador)); c.commit()

def rol_actual(nombre):
    with closing(conexion()) as c:
        u=c.execute('SELECT role FROM users WHERE username=?',(nombre,)).fetchone()
        return u['role'] if u else None


def eliminar_usuario(identificador, actor):
    with closing(conexion()) as c:
        u = c.execute('SELECT * FROM users WHERE id=?', (identificador,)).fetchone()
        if not u: raise ValueError('Usuario inexistente.')
        if u['username'] == actor: raise ValueError('No puedes eliminar tu propia cuenta.')
        if u['role'] == 'admin' and c.execute("SELECT COUNT(*) FROM users WHERE role='admin'").fetchone()[0] <= 1:
            raise ValueError('Debe quedar al menos un administrador.')
        c.execute('DELETE FROM users WHERE id=?', (identificador,)); c.commit()

def restablecer_clave(identificador, clave):
    if len(clave) < 8: raise ValueError('La contraseña debe tener al menos 8 caracteres.')
    with closing(conexion()) as c:
        if not c.execute('UPDATE users SET password=? WHERE id=?', (generate_password_hash(clave), identificador)).rowcount:
            raise ValueError('Usuario inexistente.')
        c.commit()

def cambiar_clave(nombre, actual, nueva):
    if not autenticar(nombre, actual): raise ValueError('La contraseña actual es incorrecta.')
    if len(nueva) < 8: raise ValueError('La contraseña nueva debe tener al menos 8 caracteres.')
    with closing(conexion()) as c:
        c.execute('UPDATE users SET password=? WHERE username=?', (generate_password_hash(nueva), nombre)); c.commit()
