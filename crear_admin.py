from getpass import getpass
from usuarios import registrar
registrar(input('Usuario administrador: '),getpass('Contraseña (mínimo 8 caracteres): '),'admin')
print('Administrador creado.')
