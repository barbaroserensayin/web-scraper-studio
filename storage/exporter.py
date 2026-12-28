import json
import os
import re
from datetime import datetime
from typing import List, Dict
from urllib.parse import quote_plus

import pandas as pd
from sqlalchemy import create_engine

EXPORT_DIR = "exports"


def _safe_filename(prefix: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9_-]+", "_", (prefix or "scrape_data").strip())
    clean = clean.strip("_") or "scrape_data"
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"{clean}_{stamp}"


def export_to_file(records: List[Dict[str, str]], fmt: str = "excel", filename_prefix: str = "veriler") -> str:
    """Kayıtları CSV, Excel (.xlsx) veya JSON olarak exports/ klasörüne yazar ve dosya yolunu döndürür."""
    if not records:
        raise ValueError("Dışa aktarılacak kayıt bulunamadı. Önce bir tarama çalıştırın.")

    os.makedirs(EXPORT_DIR, exist_ok=True)
    df = pd.DataFrame(records)
    base_name = _safe_filename(filename_prefix)
    fmt = (fmt or "excel").strip().lower()

    if fmt == "csv":
        path = os.path.join(EXPORT_DIR, f"{base_name}.csv")
        # utf-8-sig: Excel'de Türkçe karakterlerin bozulmaması için BOM ekler
        df.to_csv(path, index=False, encoding="utf-8-sig")
        return path

    if fmt in ("excel", "xlsx"):
        path = os.path.join(EXPORT_DIR, f"{base_name}.xlsx")
        df.to_excel(path, index=False, engine="openpyxl")
        return path

    if fmt == "json":
        path = os.path.join(EXPORT_DIR, f"{base_name}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(records, f, ensure_ascii=False, indent=2)
        return path

    raise ValueError(f"Desteklenmeyen dosya biçimi: {fmt}")


def export_to_mysql(
    records: List[Dict[str, str]],
    host: str,
    port: int,
    user: str,
    password: str,
    database: str,
    table_name: str,
    if_exists: str = "append",
) -> str:
    """Kayıtları doğrudan belirtilen MySQL tablosuna aktarır."""
    if not records:
        raise ValueError("Aktarılacak kayıt bulunamadı.")
    if not all([host.strip(), user.strip(), database.strip(), table_name.strip()]):
        raise ValueError("Host, kullanıcı adı, veritabanı ve tablo adı zorunludur.")

    safe_user = quote_plus(user.strip())
    safe_pass = quote_plus(password or "")
    conn_url = f"mysql+pymysql://{safe_user}:{safe_pass}@{host.strip()}:{int(port)}/{database.strip()}?charset=utf8mb4"

    df = pd.DataFrame(records)
    engine = create_engine(conn_url)
    try:
        df.to_sql(name=table_name.strip(), con=engine, if_exists=if_exists, index=False)
    finally:
        engine.dispose()

    return f"{len(df)} kayıt başarıyla '{database}.{table_name}' tablosuna aktarıldı ({if_exists})."
