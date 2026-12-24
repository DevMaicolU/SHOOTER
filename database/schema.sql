-- ============================================================================
-- SHOOTER v3.1 — Esquema Seguro MySQL 8.0+ (Cuentas, Estadísticas y Leaderboard)
-- Compatible con MySQL Server 8.0 local, MySQL Workbench y MySQL en la nube.
-- ============================================================================

CREATE DATABASE IF NOT EXISTS shooter_db
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_0900_ai_ci;

USE shooter_db;

-- 1. Cuentas de jugadores (contraseñas protegidas con PBKDF2-HMAC-SHA256 + sal)
CREATE TABLE IF NOT EXISTS users (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    username VARCHAR(20) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    failed_attempts SMALLINT UNSIGNED NOT NULL DEFAULT 0,
    locked_until DATETIME NULL DEFAULT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_login_at DATETIME NULL DEFAULT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_users_username (username),
    CONSTRAINT chk_users_username_len CHECK (CHAR_LENGTH(username) BETWEEN 3 AND 20)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- 2. Estadísticas acumuladas por jugador (consultas rápidas del Leaderboard Global)
CREATE TABLE IF NOT EXISTS player_stats (
    user_id BIGINT UNSIGNED NOT NULL,
    best_score INT UNSIGNED NOT NULL DEFAULT 0,
    total_score BIGINT UNSIGNED NOT NULL DEFAULT 0,
    games_played INT UNSIGNED NOT NULL DEFAULT 0,
    victories INT UNSIGNED NOT NULL DEFAULT 0,
    losses INT UNSIGNED NOT NULL DEFAULT 0,
    restarts INT UNSIGNED NOT NULL DEFAULT 0,
    total_kills INT UNSIGNED NOT NULL DEFAULT 0,
    highest_level TINYINT UNSIGNED NOT NULL DEFAULT 1,
    best_combo TINYINT UNSIGNED NOT NULL DEFAULT 1,
    current_level TINYINT UNSIGNED NOT NULL DEFAULT 1,
    current_score INT UNSIGNED NOT NULL DEFAULT 0,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id),
    KEY idx_leaderboard_rank (best_score DESC, victories DESC, updated_at ASC),
    CONSTRAINT fk_stats_user FOREIGN KEY (user_id)
        REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- 3. Historial inmutable de partidas (auditoría + UUID único anti-replay)
CREATE TABLE IF NOT EXISTS game_runs (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    user_id BIGINT UNSIGNED NOT NULL,
    client_run_id CHAR(36) NOT NULL,
    outcome ENUM('victory', 'gameover', 'restart') NOT NULL,
    score INT UNSIGNED NOT NULL,
    kills INT UNSIGNED NOT NULL DEFAULT 0,
    level_reached TINYINT UNSIGNED NOT NULL DEFAULT 1,
    max_combo TINYINT UNSIGNED NOT NULL DEFAULT 1,
    duration_seconds FLOAT UNSIGNED NOT NULL DEFAULT 0,
    played_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_game_runs_client_id (client_run_id),
    KEY idx_runs_user_played (user_id, played_at DESC),
    KEY idx_runs_top_score (score DESC, played_at ASC),
    CONSTRAINT fk_runs_user FOREIGN KEY (user_id)
        REFERENCES users (id) ON DELETE CASCADE,
    CONSTRAINT chk_runs_level CHECK (level_reached BETWEEN 1 AND 20),
    CONSTRAINT chk_runs_combo CHECK (max_combo BETWEEN 1 AND 10)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ============================================================================
-- SEGURIDAD: Usuario de mínimos privilegios para el servidor API
-- (Ejecuta "python scripts/setup_mysql.py" para generarlo con clave aleatoria,
--  o descomenta y reemplaza <CLAVE_FUERTE> si lo aplicas manualmente en Workbench)
-- ============================================================================
-- CREATE USER IF NOT EXISTS 'shooter_app'@'%' IDENTIFIED BY '<CLAVE_FUERTE>';
-- GRANT SELECT, INSERT, UPDATE, DELETE ON shooter_db.* TO 'shooter_app'@'%';
-- FLUSH PRIVILEGES;
