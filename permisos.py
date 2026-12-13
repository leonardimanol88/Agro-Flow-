"""Matriz de permisos por rol (según los usuarios del documento de requisitos)."""
ROLES = ['admin', 'tecnico', 'analista', 'productor', 'consulta']

PERMISOS = {
    'admin':     {'usuarios', 'simular', 'reportes', 'editar:parcelas', 'editar:estaciones', 'editar:lluvias', 'editar:puntos'},
    'tecnico':   {'reportes', 'editar:parcelas', 'editar:estaciones', 'editar:lluvias', 'editar:puntos'},
    'analista':  {'simular', 'reportes', 'editar:puntos'},
    'productor': {'reportes'},
    'consulta':  {'reportes'},
}

ETIQUETAS = [('usuarios', 'Administrar usuarios'), ('simular', 'Ejecutar simulaciones'),
             ('editar:parcelas', 'Registrar parcelas'), ('editar:estaciones', 'Registrar estaciones'),
             ('editar:lluvias', 'Registrar lluvias'), ('editar:puntos', 'Registrar puntos de elevación'),
             ('reportes', 'Consultar resultados, mapas y reportes')]


def puede(rol, permiso):
    return permiso in PERMISOS.get(rol, ())
