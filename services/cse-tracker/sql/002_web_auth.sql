-- Apply only to cse_bot. This migration is safe to re-run on MariaDB 10.11.
USE cse_bot;

ALTER TABLE users
  ADD COLUMN IF NOT EXISTS email VARCHAR(255) NULL,
  ADD COLUMN IF NOT EXISTS password_hash VARCHAR(255) NULL,
  ADD COLUMN IF NOT EXISTS role ENUM('user','admin') NOT NULL DEFAULT 'user',
  ADD COLUMN IF NOT EXISTS last_login_at TIMESTAMP NULL DEFAULT NULL;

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
