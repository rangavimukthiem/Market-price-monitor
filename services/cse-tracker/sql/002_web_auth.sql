-- Apply only to cse_bot. This migration is safe to re-run on MariaDB 10.11.
USE cse_bot;

ALTER TABLE users
  ADD COLUMN IF NOT EXISTS email VARCHAR(255) NULL,
  ADD COLUMN IF NOT EXISTS password_hash VARCHAR(255) NULL,
  ADD COLUMN IF NOT EXISTS role ENUM('user','admin') NOT NULL DEFAULT 'user',
  ADD COLUMN IF NOT EXISTS last_login_at TIMESTAMP NULL DEFAULT NULL;

-- /start registration and announcement lookups rely on one row per Telegram ID.
SET @telegram_index_exists = (
  SELECT COUNT(*) FROM (
    SELECT index_name FROM information_schema.statistics
    WHERE table_schema = DATABASE() AND table_name = 'users' AND non_unique = 0
    GROUP BY index_name
    HAVING COUNT(*) = 1 AND MAX(column_name) = 'telegram_id'
  ) AS telegram_indexes
);
SET @telegram_index_sql = IF(@telegram_index_exists = 0,
  'CREATE UNIQUE INDEX uq_users_telegram_id ON users (telegram_id)', 'SELECT 1');
PREPARE telegram_index_stmt FROM @telegram_index_sql;
EXECUTE telegram_index_stmt;
DEALLOCATE PREPARE telegram_index_stmt;

-- MariaDB permits multiple NULL values in a UNIQUE index.
SET @email_index_exists = (
  SELECT COUNT(*) FROM information_schema.statistics
  WHERE table_schema = DATABASE() AND table_name = 'users' AND index_name = 'uq_users_email'
);
SET @email_index_sql = IF(@email_index_exists = 0,
  'CREATE UNIQUE INDEX uq_users_email ON users (email)', 'SELECT 1');
PREPARE email_index_stmt FROM @email_index_sql;
EXECUTE email_index_stmt;
DEALLOCATE PREPARE email_index_stmt;

CREATE TABLE IF NOT EXISTS admin_actions (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  admin_telegram_id BIGINT NOT NULL,
  action VARCHAR(100) NOT NULL,
  target_id VARCHAR(128) NULL,
  details JSON NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_admin_actions_created_at (created_at),
  INDEX idx_admin_actions_admin (admin_telegram_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Grant runtime DML access only on this shared application database.
-- Apply this migration as a MariaDB administrator with GRANT OPTION.
GRANT SELECT, INSERT, UPDATE, DELETE ON cse_bot.* TO 'ekafy_admin'@'%';
