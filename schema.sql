-- =====================================================================
--  Reparto de cuenta · Moure v2
--  Esquema para MySQL 8 / MariaDB 10.4+ (probado en MariaDB 10.4)
--
--  Cómo importarlo:
--    1) phpMyAdmin → pestaña "Importar" → selecciona este archivo → Continuar.
--       (No hace falta crear antes la base de datos: este script la crea).
--    2) Consola:
--       mysql -h 127.0.0.1 -P 3308 -u root --default-character-set=utf8mb4 < schema.sql
--
--  El script es idempotente: puede ejecutarse varias veces sin perder datos.
-- =====================================================================

CREATE DATABASE IF NOT EXISTS `reparto_cuenta_moure`
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE `reparto_cuenta_moure`;

-- ---------------------------------------------------------------------
--  cenas: una fila por cada cálculo guardado en el historial.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `cenas` (
  `id`               INT UNSIGNED     NOT NULL AUTO_INCREMENT,
  `titulo`           VARCHAR(120)     NOT NULL DEFAULT 'Cena sin título',
  `total_cuenta`     DECIMAL(10,2)    NOT NULL,
  `precio_vino`      DECIMAL(10,2)    NOT NULL DEFAULT 0.00,
  `num_comensales`   SMALLINT UNSIGNED NOT NULL,
  `num_no_bebedores` SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  `modo_calculo`     ENUM('moure_v1','corregido') NOT NULL DEFAULT 'corregido',
  `notas`            VARCHAR(500)     NULL DEFAULT NULL,
  `creado_en`        TIMESTAMP        NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_cenas_creado_en` (`creado_en`),
  CONSTRAINT `chk_cenas_total_no_negativo`  CHECK (`total_cuenta` >= 0),
  CONSTRAINT `chk_cenas_vino_no_negativo`   CHECK (`precio_vino` >= 0),
  CONSTRAINT `chk_cenas_vino_menor_igual`   CHECK (`precio_vino` <= `total_cuenta`),
  CONSTRAINT `chk_cenas_comensales`         CHECK (`num_comensales` >= 1),
  CONSTRAINT `chk_cenas_al_menos_un_bebedor` CHECK (`num_no_bebedores` < `num_comensales`)
) ENGINE=InnoDB
  DEFAULT CHARSET=utf8mb4
  COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
--  desglose_cenas: conceptos (comida, vino, ajuste de redondeo...) que
--  componen cada cena, separando lo que paga el grupo de bebedores y el
--  de no bebedores. Se borran en cascada al eliminar la cena.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `desglose_cenas` (
  `id`                    INT UNSIGNED  NOT NULL AUTO_INCREMENT,
  `cena_id`               INT UNSIGNED  NOT NULL,
  `concepto`              VARCHAR(100)  NOT NULL,
  `importe_bebedores`     DECIMAL(10,2) NOT NULL DEFAULT 0.00,
  `importe_no_bebedores`  DECIMAL(10,2) NOT NULL DEFAULT 0.00,
  `diferencia_redondeo`   DECIMAL(10,2) NOT NULL DEFAULT 0.00,
  PRIMARY KEY (`id`),
  KEY `idx_desglose_cena_id` (`cena_id`),
  CONSTRAINT `fk_desglose_cenas_cena`
    FOREIGN KEY (`cena_id`) REFERENCES `cenas` (`id`)
    ON DELETE CASCADE
    ON UPDATE CASCADE
) ENGINE=InnoDB
  DEFAULT CHARSET=utf8mb4
  COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
--  Datos de ejemplo opcionales (descomenta si quieres ver el historial
--  con contenido desde el primer momento).
-- ---------------------------------------------------------------------
-- INSERT INTO `cenas`
--   (`titulo`, `total_cuenta`, `precio_vino`, `num_comensales`, `num_no_bebedores`, `modo_calculo`, `notas`)
-- VALUES
--   ('Cena de equipo', 80.00, 20.00, 6, 2, 'corregido', 'Caso por defecto del ejercicio');
--
-- SET @ultima_cena = LAST_INSERT_ID();
-- INSERT INTO `desglose_cenas`
--   (`cena_id`, `concepto`, `importe_bebedores`, `importe_no_bebedores`, `diferencia_redondeo`)
-- VALUES
--   (@ultima_cena, 'Comida (reparto entre todos)', 40.00, 20.00, 0.00),
--   (@ultima_cena, 'Vino (solo entre bebedores)',  20.00,  0.00, 0.00);
