import json
import os
import sqlite3
from datetime import datetime
from typing import List, Dict, Optional, Any

DB_PATH = os.path.join("storage", "favorites.db")

DEFAULT_CARD_PRESETS = [
    (
        "article.product_pod",
        "css",
        "Ürün Kartı (BooksToScrape)",
        "Her bir kitap veya ürün kutusunu kapsar. Klasik e-ticaret ve test kataloglarında sık kullanılır.",
    ),
    (
        "article.Box-row",
        "css",
        "GitHub Trend Satırı",
        "GitHub Trending sayfasındaki her bir açık kaynak proje satırını ayrı kayıt olarak seçer.",
    ),
    (
        "tr.athing",
        "css",
        "Hacker News Haber Satırı",
        "Hacker News ana sayfasındaki her bir haber tablo satırını (tr) kapsar.",
    ),
    (
        "table tbody tr",
        "css",
        "HTML Tablo Veri Satırı",
        "Döviz, borsa, puan durumu veya istatistik tablolarında başlık hariç her veri satırını seçer.",
    ),
    (
        "table tr",
        "css",
        "Tüm Tablo Satırları",
        "tbody etiketi bulunmayan basit HTML tablolarında tüm satırları tek tek yakalar.",
    ),
    (
        "div.quote",
        "css",
        "Alıntı / Kutu Kartı",
        "QuotesToScrape gibi kart tabanlı listelerde her bir alıntı veya içerik kutusunu seçer.",
    ),
    (
        "article",
        "css",
        "Genel Haber / Blog Kartı",
        "Modern haber siteleri ve blog listelerinde her bir makale özet kartını (<article>) yakalar.",
    ),
    (
        "div.product-card, div.card",
        "css",
        "Genel E-Ticaret / İlan Kartı",
        "Bootstrap ve modern arayüzlerdeki yaygın ürün veya ilan kartı sınıflarını seçer.",
    ),
    (
        "ul li",
        "css",
        "Liste Maddesi (ul > li)",
        "Sırasız HTML listelerindeki her bir maddeyi ayrı bir kayıt satırı olarak çeker.",
    ),
    (
        "//article",
        "xpath",
        "XPath Makale Kapsayıcısı",
        "XPath kullanarak sayfadaki tüm <article> kapsayıcı kartlarını seçer.",
    ),
    (
        "//table//tr",
        "xpath",
        "XPath Tablo Satırı",
        "XPath kullanarak sayfadaki HTML tablolarının tüm satırlarını yakalar.",
    ),
]

DEFAULT_FILTER_PRESETS = [
    (
        "Başlık (h2 / h3)",
        "Baslik",
        "h2, h3",
        "css",
        "text",
        "trim",
        "Kart içindeki ana başlık metnini (h2 veya h3) fazla boşlukları temizleyerek çeker.",
    ),
    (
        "Başlık Linki (Metin)",
        "Baslik",
        "h2 a, h3 a",
        "css",
        "text",
        "trim",
        "Başlık içindeki tıklanabilir bağlantının görünen yazısını çeker.",
    ),
    (
        "Başlık Linki (URL)",
        "Link",
        "h2 a, h3 a",
        "css",
        "href",
        "trim",
        "Başlık bağlantısının adresini otomatik olarak tam URL (https://...) biçiminde çeker.",
    ),
    (
        "Fiyat (Sayısal Temizleme)",
        "Fiyat",
        ".price, .price_color, [class*=price]",
        "css",
        "text",
        "number",
        "Fiyat alanını yakalar, TL/$/£ gibi simgeleri atıp Excel'de hesaplanabilir saf sayıya çevirir.",
    ),
    (
        "Açıklama / Özet (p)",
        "Aciklama",
        "p",
        "css",
        "text",
        "trim",
        "Kart içindeki paragraf açıklamasını veya kısa özeti temiz metin olarak alır.",
    ),
    (
        "Görsel URL (img src)",
        "Gorsel",
        "img",
        "css",
        "src",
        "trim",
        "Kart içindeki ilk ürün veya haber görselinin tam URL adresini çeker.",
    ),
    (
        "Tam Başlık (title niteliği)",
        "TamBaslik",
        "h3 a",
        "css",
        "title",
        "trim",
        "Üç nokta (...) ile kısaltılan uzun başlıklarda HTML title özelliğindeki tam metni alır.",
    ),
    (
        "Tablo 1. Sütun",
        "Sutun1",
        "td:nth-child(1)",
        "css",
        "text",
        "trim",
        "HTML tablo satırındaki (tr) birinci hücrenin metnini çeker.",
    ),
    (
        "Tablo 2. Sütun",
        "Sutun2",
        "td:nth-child(2)",
        "css",
        "text",
        "trim",
        "HTML tablo satırındaki (tr) ikinci hücrenin metnini çeker.",
    ),
    (
        "Tablo 3. Sütun",
        "Sutun3",
        "td:nth-child(3)",
        "css",
        "text",
        "trim",
        "HTML tablo satırındaki (tr) üçüncü hücrenin metnini çeker.",
    ),
    (
        "Genel Link (a href)",
        "Link",
        "a",
        "css",
        "href",
        "trim",
        "Kart içindeki ilk <a> etiketinin bağlantısını tam URL olarak çeker.",
    ),
    (
        "Yayın Tarihi (time)",
        "Tarih",
        "time",
        "css",
        "text",
        "trim",
        "Haber ve blog kartlarındaki <time> etiketinden yayın tarihini çeker.",
    ),
    (
        "Sayfa Başlığı (<title>)",
        "SayfaBasligi",
        "title",
        "css",
        "text",
        "trim",
        "Kapsayıcı seçilmediğinde tarayıcı sekmesinde görünen ana sayfa başlığını çeker.",
    ),
]


def get_connection() -> sqlite3.Connection:
    os.makedirs("storage", exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Favori siteler, kart seçicileri ve filtre şablonları tablolarını oluşturur."""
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

        conn.execute("""
            CREATE TABLE IF NOT EXISTS card_presets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                selector TEXT UNIQUE NOT NULL,
                selector_type TEXT NOT NULL DEFAULT 'css',
                label TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                is_builtin INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS filter_presets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                preset_name TEXT UNIQUE NOT NULL,
                col_name TEXT NOT NULL,
                selector TEXT NOT NULL,
                selector_type TEXT NOT NULL DEFAULT 'css',
                attribute TEXT NOT NULL DEFAULT 'text',
                clean_mode TEXT NOT NULL DEFAULT 'trim',
                description TEXT NOT NULL DEFAULT '',
                is_builtin INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL
            )
        """)

        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        for sel, stype, lbl, desc in DEFAULT_CARD_PRESETS:
            conn.execute(
                """
                INSERT OR IGNORE INTO card_presets
                (selector, selector_type, label, description, is_builtin, updated_at)
                VALUES (?, ?, ?, ?, 1, ?)
                """,
                (sel, stype, lbl, desc, now),
            )

        for pname, col, sel, stype, attr, clean, desc in DEFAULT_FILTER_PRESETS:
            conn.execute(
                """
                INSERT OR IGNORE INTO filter_presets
                (preset_name, col_name, selector, selector_type, attribute, clean_mode, description, is_builtin, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (pname, col, sel, stype, attr, clean, desc, now),
            )

        conn.commit()


# -------------------- FAVORİ SİTELER --------------------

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
                clean_name, url.strip(), engine, (item_selector or "").strip(),
                item_selector_type, filters_json, (pagination_selector or "").strip(),
                int(max_pages), float(delay_min), float(delay_max),
                int(max_retries), now,
            ),
        )
        conn.commit()
    return f"'{clean_name}' favorilere kaydedildi."


def list_favorite_names() -> List[str]:
    with get_connection() as conn:
        rows = conn.execute("SELECT name FROM favorites ORDER BY name ASC").fetchall()
    return [row["name"] for row in rows]


def get_favorite(name: str) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM favorites WHERE name = ?", (name,)).fetchone()
    if not row:
        return None
    data = dict(row)
    data["filters"] = json.loads(data.pop("filters_json", "[]"))
    return data


def delete_favorite(name: str) -> str:
    with get_connection() as conn:
        conn.execute("DELETE FROM favorites WHERE name = ?", (name,))
        conn.commit()
    return f"'{name}' favorilerden silindi."


# -------------------- KAPSAYICI KART ŞABLONLARI --------------------

def list_card_presets() -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM card_presets ORDER BY is_builtin ASC, label ASC"
        ).fetchall()
    return [dict(r) for r in rows]


def get_card_preset(selector: str) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM card_presets WHERE selector = ?", ((selector or "").strip(),)
        ).fetchone()
    return dict(row) if row else None


def save_card_preset(selector: str, selector_type: str, label: str, description: str) -> str:
    clean_sel = (selector or "").strip()
    if not clean_sel:
        raise ValueError("Kaydedilecek kapsayıcı kart seçicisi boş olamaz.")
    clean_type = "xpath" if (selector_type or "").strip().lower() == "xpath" else "css"
    clean_label = (label or "").strip() or f"Özel Kart ({clean_sel})"
    clean_desc = (description or "").strip() or f"Kullanıcı tarafından kaydedilen özel {clean_type.upper()} kart seçicisi."
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO card_presets (selector, selector_type, label, description, is_builtin, updated_at)
            VALUES (?, ?, ?, ?, 0, ?)
            ON CONFLICT(selector) DO UPDATE SET
                selector_type=excluded.selector_type,
                label=excluded.label,
                description=excluded.description,
                is_builtin=0,
                updated_at=excluded.updated_at
            """,
            (clean_sel, clean_type, clean_label, clean_desc, now),
        )
        conn.commit()
    return f"'{clean_sel}' kart listesine kaydedildi."


def delete_card_preset(selector: str) -> str:
    clean_sel = (selector or "").strip()
    if not clean_sel:
        raise ValueError("Silmek için önce listeden bir kart seçicisi seçin.")
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM card_presets WHERE selector = ?", (clean_sel,))
        conn.commit()
    if cur.rowcount == 0:
        return f"'{clean_sel}' kayıtlı kart listesinde bulunamadı."
    return f"'{clean_sel}' kart listesinden silindi."


# -------------------- VERİ FİLTRESİ ŞABLONLARI --------------------

def list_filter_presets() -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM filter_presets ORDER BY is_builtin ASC, preset_name ASC"
        ).fetchall()
    return [dict(r) for r in rows]


def get_filter_preset(preset_name: str) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM filter_presets WHERE preset_name = ?", ((preset_name or "").strip(),)
        ).fetchone()
    return dict(row) if row else None


def save_filter_preset(
    preset_name: str,
    col_name: str,
    selector: str,
    selector_type: str = "css",
    attribute: str = "text",
    clean_mode: str = "trim",
    description: str = "",
) -> str:
    clean_col = (col_name or "").strip()
    clean_sel = (selector or "").strip()
    if not clean_col or not clean_sel:
        raise ValueError("Sütun Adı ve Seçici alanları boş bırakılamaz.")
    clean_pname = (preset_name or "").strip() or f"{clean_col} ({clean_sel})"
    clean_type = "xpath" if (selector_type or "").strip().lower() == "xpath" else "css"
    clean_attr = (attribute or "text").strip() or "text"
    clean_mode_val = (clean_mode or "trim").strip().lower() or "trim"
    clean_desc = (description or "").strip() or f"{clean_col} sütunu için kayıtlı {clean_type.upper()} filtresi ({clean_sel})."
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO filter_presets (
                preset_name, col_name, selector, selector_type, attribute,
                clean_mode, description, is_builtin, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)
            ON CONFLICT(preset_name) DO UPDATE SET
                col_name=excluded.col_name,
                selector=excluded.selector,
                selector_type=excluded.selector_type,
                attribute=excluded.attribute,
                clean_mode=excluded.clean_mode,
                description=excluded.description,
                is_builtin=0,
                updated_at=excluded.updated_at
            """,
            (clean_pname, clean_col, clean_sel, clean_type, clean_attr, clean_mode_val, clean_desc, now),
        )
        conn.commit()
    return f"'{clean_pname}' filtre listesine kaydedildi."


def delete_filter_preset(preset_name: str) -> str:
    clean_pname = (preset_name or "").strip()
    if not clean_pname:
        raise ValueError("Silmek için önce listeden bir filtre şablonu seçin.")
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM filter_presets WHERE preset_name = ?", (clean_pname,))
        conn.commit()
    if cur.rowcount == 0:
        return f"'{clean_pname}' kayıtlı filtre listesinde bulunamadı."
    return f"'{clean_pname}' filtre listesinden silindi."


init_db()
