[app]
# Título y paquete de la aplicación Android (APK)
title = SHOOTER
package.name = shooter
package.domain = com.maicol

# Carpeta raíz del proyecto
source.dir = .
source.include_exts = py,png,jpg,wav,mp3,json

# Excluir servidor, recetas de compilación, pruebas, scripts y secretos del APK final
source.exclude_dirs = .git,.github,.venv,.vscode,.pytest_cache,.ruff_cache,build,dist,bin,data,database,p4a_recipes,scripts,server,tests
source.exclude_patterns = .env,.env.*,*.spec,render.yaml,requirements-server.txt,requirements-dev.txt,README.md

# Versión
version = 3.2.0

# Dependencias dentro del APK:
# - openssl + certifi: permiten HTTPS seguro hacia Render desde Android
# - sdl2 + pygame (2.1.3 vía receta local): compatible con Python 3.11.5 y NDK 25b
requirements = python3,openssl,certifi,sdl2,pygame

# Icono HD 512x512 y pantalla completa vertical
icon.filename = %(source.dir)s/assets/images/app_icon.png
orientation = portrait
fullscreen = 1

# python-for-android fijado a v2024.01.21 (Python 3.11.5 + NDK 25b + Gradle 8.0.2)
p4a.branch = v2024.01.21
p4a.bootstrap = sdl2
p4a.local_recipes = %(source.dir)s/p4a_recipes

# Permisos y destino Android
android.permissions = INTERNET,ACCESS_NETWORK_STATE
android.api = 33
android.minapi = 24
android.ndk = 25b
android.skip_update = True
android.archs = arm64-v8a
# Guarda sesión, récord y progreso en el directorio privado escribible de la app.
android.private_storage = True
android.allow_backup = True
android.accept_sdk_license = True

[buildozer]
log_level = 2
warn_on_root = 0
