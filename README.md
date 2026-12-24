# 🚀 SHOOTER v3.1 — Edición PC, Teléfono (APK) & Leaderboard Global MySQL

Juego arcade de naves espaciales en 2D hecho con **Python** y **pygame-ce**, adaptado
para **PC** y **teléfono / pantallas táctiles** con interfaz escalada en **porcentaje**,
**7 niveles**, **Jefe Final OMEGA**, **final cinematográfico**, sistema de **cuentas con
usuario y contraseña** y **Leaderboard Global seguro sobre MySQL 8.0**.

> Hecho por **Maicol** · v3.1.0

---

## ✨ Características principales

- **Cuentas de usuario + Leaderboard Global sobre MySQL 8.0**:
  - Pantalla de **Inicio de Sesión y Registro** (`AuthScene`) con soporte para teclado de PC,
    teclado nativo de Android (`start_text_input`) y **teclado táctil integrado**.
  - Guarda automáticamente cada partida cuando **pierdes** (`gameover`), **reinicias con
    progreso** (`restart`) o **ganas todo el juego** (`victory`).
  - **Leaderboard Global** (`LeaderboardScene`) con Top mundial, tu posición exacta
    (`#N de M`), victorias, derrotas, reinicios, bajas totales, mejor combo y cuántos puntos
    te faltan para superar al siguiente jugador.
  - **Cola offline automática**: si se cae el internet del teléfono al terminar una partida,
    se guarda localmente y se sincroniza en cuanto vuelve la conexión.
- **Seguridad pensada para distribuir como APK a cualquiera**:
  - Arquitectura segura **`Juego / APK  ──HTTPS/JSON──▶  Servidor API (server/)  ──PyMySQL──▶  MySQL 8.0`**:
    el APK **nunca** contiene credenciales de MySQL ni se conecta al puerto `3306`.
  - Contraseñas protegidas con **PBKDF2-HMAC-SHA256 (600,000 iteraciones + sal aleatoria)** y
    verificación en tiempo constante (`hmac.compare_digest`).
  - **Consultas 100 % parametrizadas** (`%s`), cero vulnerabilidad a inyección SQL.
  - **Usuario MySQL de mínimos privilegios** (`shooter_app` solo tiene `SELECT, INSERT, UPDATE, DELETE` en `shooter_db.*`).
  - **Protección contra fuerza bruta y spam**: bloqueo temporal de cuenta (5 min tras 5 fallos) y *rate limiting* por IP.
  - **Tokens firmados HMAC-SHA256** (el cliente nunca puede suplantar otro `user_id`) y
    **validación anti-trampas** + UUID único anti-duplicados (`client_run_id`).
- **Jugable en teléfono y en PC con escala en porcentaje (`UILayout`)**:
  - Controles multitáctiles (`<`, `>`, `FUEGO`, `AUTO`, `NOVA`, arrastre directo en pantalla).
  - Ventana redimensionable y botón **Vista: Teléfono / PC** (`F4` o `--mobile`).
  - **7 niveles progresivos**, **5 Power-Ups**, **Nova de Plasma**, combos hasta `x5`,
    **Jefe Final OMEGA** de 3 fases y **Final cinematográfico**.

---

## 🗄️ Configuración de la Base de Datos MySQL 8.0

### 1. Instalar dependencias del servidor MySQL/API
```powershell
pip install -r requirements.txt
pip install -r requirements-server.txt
```

### 2. Crear la base de datos y el usuario seguro (2 opciones)

**Opción A — Asistente automático seguro (Recomendado):**
```powershell
python scripts/setup_mysql.py
```
El script te pedirá tu contraseña de MySQL de forma oculta, ejecutará
[`database/schema.sql`](database/schema.sql), creará el usuario restringido `shooter_app`
con contraseña aleatoria, generará un secreto HMAC y creará el archivo `.env` (ignorado por Git).

**Opción B — Manualmente en MySQL Workbench 8.0:**
1. Abre [`database/schema.sql`](database/schema.sql) en MySQL Workbench y ejecútalo.
2. Crea el usuario restringido `shooter_app` (ver comentarios al final de `schema.sql`).
3. Copia `.env.example` a `.env` y coloca tus credenciales.

### 3. Encender el servidor API y jugar
```powershell
# Terminal 1: iniciar el servidor API conectado a MySQL
python -m server

# Terminal 2: abrir el juego en PC (pedirá iniciar sesión / crear cuenta)
python main.py

# O abrir directamente en vista vertical de teléfono
python main.py --mobile
```

> [!TIP]
> Para probar desde un teléfono en tu mismo Wi-Fi, el servidor muestra tu IP LAN al arrancar
> (ej. `http://192.168.1.50:8000`). Puedes escribir esa URL tocando **SERVIDOR API** en la
> pantalla de inicio de sesión.

---

## 📱 Cómo publicarlo en un APK para que cualquiera en el mundo juegue

1. **Sube la base de datos MySQL y `server/` a la nube** (por ejemplo **Railway**, **Render + Aiven MySQL / TiDB Cloud** o un VPS con HTTPS):
   - Importa [`database/schema.sql`](database/schema.sql) en tu instancia MySQL en la nube.
   - Despliega la carpeta `server/` con variables de entorno: `SHOOTER_ENV=production`, `SHOOTER_DB_ENGINE=mysql`, `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_SSL=true`, `SHOOTER_API_SECRET`.
2. **Apunta el cliente a tu URL pública HTTPS**:
   - Define `DEFAULT_API_URL = "https://tu-servidor-shooter.up.railway.app"` en `shooter/config.py` (o `SHOOTER_API_URL`).
   - **No incluyas `.env` ni la carpeta `server/` dentro del APK**: el cliente `shooter/network.py` solo usa la biblioteca estándar de Python (`urllib.request`), sin drivers C que rompan el empaquetado.
3. **Empaqueta el APK o versión móvil**:
   - **Android APK**: con `buildozer` / `python-for-android` usando `requirements = python3,pygame-ce` y permisos `INTERNET`.
   - **Web móvil instantánea (Android + iOS)**: `pip install pygbag` y `pygbag .`.

---

## 🎮 Controles

| Acción | PC | Teléfono / Táctil |
|---|---|---|
| Moverse | `←` `→` o `A` `D` | Botones `<` `>` o arrastrar dedo |
| Disparar | `ESPACIO` | Botón `FUEGO` o activar `AUTO` |
| Nova de Plasma (100%) | `SHIFT`, `X` o `B` | Botón `NOVA!` |
| Leaderboard Global | `L` | Botón `LEADERBOARD` |
| Pausa / Sonido / Táctil | `P`/`ESC`, `M`, `T` | Botones `||`, `ON/OFF`, `TAC` |
| Vista Teléfono / PC | `F4` | Botón `Vista: Teléfono / PC` |

## 🧪 Pruebas y calidad

```powershell
pytest -v
ruff check .
```
