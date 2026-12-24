[app]
# Título y paquete de la aplicación Android (APK)
title = SHOOTER
package.name = shooter
package.domain = com.maicol

# Carpeta raíz del proyecto
source.dir = .
source.include_exts = py,png,jpg,wav,mp3,json

# Excluir servidor, pruebas, scripts, secretos y entornos virtuales del APK
source.exclude_dirs = .git,.github,.venv,.vscode,.pytest_cache,.ruff_cache,build,dist,bin,data,database,scripts,server,tests
source.exclude_patterns = .env,.env.*,*.spec,render.yaml,requirements-server.txt,requirements-dev.txt,README.md

# Versión
version = 3.2.0

# Dependencias dentro del APK:
# - openssl + certifi: permiten HTTPS seguro hacia Render desde Android
# - sdl2 + pygame: receta oficial de python-for-android
requirements = python3,openssl,certifi,sdl2,pygame

# Icono HD 512x512 y pantalla completa vertical
icon.filename = %(source.dir)s/assets/images/app_icon.png
orientation = portrait
fullscreen = 1

# Bootstrap SDL2 y permisos Android
p4a.bootstrap = sdl2
android.permissions = INTERNET,ACCESS_NETWORK_STATE
android.api = 33
android.minapi = 24
android.ndk = 25b
android.skip_update = True
android.archs = arm64-v8a
android.allow_backup = True
android.accept_sdk_license = True

[buildozer]
log_level = 2
warn_on_root = 0
