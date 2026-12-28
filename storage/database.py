import sqlite3
import json
import os
from datetime import datetime
from typing import List, Dict, Optional, Any

DB_PATH = os.path.join("storage", "favorites.db")


def get_connection() -> sqlite3.Connection:
    os.makedirs("storage", exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Favori siteler ve filtre şablonları tablosunu oluşturur."""
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS favorites (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL,
                url TEXT NOT NULL,
                engine TEXT NOT NULL DEFAULT 'bs4',
                item_selector TEXT DEFAULT '',
                item_selector_type TEXT DEFAULT 'css',
                filters_json TEXT NOT NULL DEFAULT '[]',
                pagination_selector TEXT DEFAULT '',
                max_pages INTEGER DEFAULT 1,
                delay_min REAL DEFAULT 1.0,
                delay_max REAL DEFAULT 3.0,
                max_retries INTEGER DEFAULT 3,
                updated_at TEXT NOT NULL
            )
        """)
        conn.commit()


def save_favorite(
    name: str,
    url: str,
    engine: str,
    item_selector: str,
    item_selector_type: str,
    filters: List[Dict[str, Any]],
    pagination_selector: str = "",
    max_pages: int = 1,
    delay_min: float = 1.0,
    delay_max: float = 3.0,
    max_retries: int = 3,
) -> str:
    """Yeni favori site kaydeder veya aynı isimde varsa günceller."""
    clean_name = name.strip()
    if not clean_name:
        raise ValueError("Favori adı boş olamaz.")

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    filters_json = json.dumps(filters, ensure_ascii=False)

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO favorites (
                name, url, engine, item_selector, item_selector_type,
                filters_json, pagination_selector, max_pages,
                delay_min, delay_max, max_retries, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(name) DO UPDATE SET
                url=excluded.url,
                engine=excluded.engine,
                item_selector=excluded.item_selector,
                item_selector_type=excluded.item_selector_type,
                filters_json=excluded.filters_json,
                pagination_selector=excluded.pagination_selector,
                max_pages=excluded.max_pages,
                delay_min=excluded.delay_min,
                delay_max=excluded.delay_max,
                max_retries=excluded.max_retries,
                updated_at=excluded.updated_at
            """,
            (
                clean_name, url.strip(), engine, item_selector.strip(),
                item_selector_type, filters_json, pagination_selector.strip(),
                int(max_pages), float(delay_min), float(delay_max),
                int(max_retries), now
            ),
        )
        conn.commit()
    return f"'{clean_name}' favorilere kaydedildi."


def list_favorite_names() -> List[str]:
    """Kayıtlı tüm favori isimlerini alfabetik döndürür."""
    with get_connection() as conn:
        rows = conn.execute("SELECT name FROM favorites ORDER BY name ASC").fetchall()
    return [row["name"] for row in rows]


def get_favorite(name: str) -> Optional[Dict[str, Any]]:
    """Seçilen favori sitenin tüm ayarlarını ve filtrelerini getirir."""
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM favorites WHERE name = ?", (name,)).fetchone()
    if not row:
        return None
    data = dict(row)
    data["filters"] = json.loads(data.pop("filters_json", "[]"))
    return data


def delete_favorite(name: str) -> str:
    """Seçilen favoriyi veritabanından siler."""
    with get_connection() as conn:
        conn.execute("DELETE FROM favorites WHERE name = ?", (name,))
        conn.commit()
    return f"'{name}' favorilerden silindi."


# Modül yüklendiğinde tabloyu hazırla
init_db()
