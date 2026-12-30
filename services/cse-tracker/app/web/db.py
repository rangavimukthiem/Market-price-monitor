"""Small synchronous MariaDB/Redis access layer. The web service never polls CSE."""
import json
import os
from contextlib import contextmanager

import mysql.connector
from mysql.connector.pooling import MySQLConnectionPool
import redis

_pool = None
_redis = None


def pool():
    global _pool
    if _pool is None:
        _pool = MySQLConnectionPool(pool_name="cse_web", pool_size=5,
            host=os.getenv("DB_HOST", "ekafy-mariadb"), port=int(os.getenv("DB_PORT", "3306")),
            database=os.getenv("DB_NAME", "cse_bot"), user=os.getenv("DB_USER", "cse_bot"),
            password=os.environ["DB_PASSWORD"], autocommit=False)
    return _pool


@contextmanager
def connection():
    conn = pool().get_connection()
    try:
        yield conn
    finally:
        conn.close()


def query(sql, params=(), one=False):
    with connection() as conn:
        cur = conn.cursor(dictionary=True)
        try:
            cur.execute(sql, params)
            return cur.fetchone() if one else cur.fetchall()
        finally:
            cur.close()


def execute(sql, params=()):
    with connection() as conn:
        cur = conn.cursor()
        try:
            cur.execute(sql, params)
            result = cur.lastrowid
            conn.commit()
            return result
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()


def redis_client():
    global _redis
    if _redis is None:
        _redis = redis.Redis.from_url(os.getenv("REDIS_URL", "redis://ekafy-redis:6379/2"), decode_responses=True, socket_connect_timeout=2)
    return _redis


def audit(admin_id, action, target_id=None, details=None):
    execute("INSERT INTO admin_actions (admin_telegram_id, action, target_id, details) VALUES (%s,%s,%s,%s)",
            (admin_id, action, str(target_id) if target_id is not None else None,
             json.dumps(details or {}, separators=(",", ":"))))


def user_by_id(telegram_id):
    return query("SELECT telegram_id,email,password_hash,role,active,tier FROM users WHERE telegram_id=%s", (telegram_id,), one=True)


def user_by_email(email):
    return query("SELECT telegram_id,email,password_hash,role,active,tier FROM users WHERE email=%s", (email,), one=True)
