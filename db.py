import os
import pymysql
from pymysql.cursors import DictCursor
from contextlib import contextmanager

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "127.0.0.1"),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", ""),
    "database": os.getenv("DB_NAME", "streetfood"),
    "cursorclass": DictCursor,
    "charset": "utf8mb4",
    "autocommit": True,
}

def get_connection():
    return pymysql.connect(**DB_CONFIG)

@contextmanager
def db_cursor():
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            yield cur
    finally:
        conn.close()
