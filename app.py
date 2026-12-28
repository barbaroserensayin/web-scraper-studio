import queue
import re

def _clean_url(raw_url: str) -> str:
    """Yanlışlıkla yapıştırılan Markdown [url](url) veya boşluklu linkleri temizler."""
    text = (raw_url or "").strip()
    md_match = re.search(r"\((https?://[^)\s]+)\)", text)
    if md_match:
        return md_match.group(1).strip()
    url_match = re.search(r"https?://[^\s\]<>]+", text)
    if url_match:
        return url_match.group(0).strip('"').strip("'")
    return text

import threading
from typing import List, Dict, Any

import gradio as gr
import pandas as pd

from storage.database import (
    init_db,
    save_favorite,
    list_favorite_names,
    get_favorite,
    delete_favorite,
)
from storage.exporter import export_to_file, export_to_mysql
from engines.base import ScrapeJobConfig
from engines.factory import run_scrape_job

init_db()

ENGINE_CHOICES = [
    ("Hafif HTML (Requests + BeautifulSoup)", "bs4"),
    ("Tam Kapsamlı Çatı (Scrapy)", "scrapy"),
    ("Tarayıcı Otomasyonu (Playwright - JS)", "playwright"),
    ("Tarayıcı Otomasyonu (Selenium - JS)", "selenium"),
    ("Hazır Scraping API (ScraperAPI)", "scraperapi"),
]

FILTER_HEADERS = ["Sütun Adı", "Seçici", "Tip (css/xpath)", "Özellik (text/href/src/title)", "Temizleme (trim/number/lower/upper/none)"]

DEFAULT_FILTERS = [
    ["Kitap", "h3 a", "css", "title", "trim"],
    ["Fiyat", ".price_color", "css", "text", "number"],
    ["Link", "h3 a", "css", "href", "trim"],
]


def _table_to_filters(table_data: Any) -> List[Dict[str, str]]:
    """Gradio Dataframe çıktısını (pandas veya liste) standart filtre sözlüğüne çevirir."""
    rows = []
    if isinstance(table_data, pd.DataFrame):
        rows = table_data.values.tolist()
    elif isinstance(table_data, dict) and "data" in table_data:
        rows = table_data["data"]
    elif isinstance(table_data, list):
        rows = table_data

    filters = []
    for row in rows:
        if not row or len(row) < 2:
            continue
        name = str(row[0] if row[0] is not None else "").strip()
        selector = str(row[1] if row[1] is not None else "").strip()
        if not name or not selector:
            continue
        sel_type = str(row[2] if len(row) > 2 and row[2] else "css").strip().lower()
        attr = str(row[3] if len(row) > 3 and row[3] else "text").strip()
        clean_mode = str(row[4] if len(row) > 4 and row[4] else "trim").strip().lower()
        filters.append({
            "name": name,
            "selector": selector,
            "selector_type": sel_type if sel_type in ("css", "xpath") else "css",
            "attribute": attr or "text",
            "clean_mode": clean_mode or "trim",
        })
    return filters


def _filters_to_table(filters: List[Dict[str, Any]]) -> List[List[str]]:
    if not filters:
        return [["", "", "css", "text", "trim"]]
    return [
        [
            f.get("name", ""),
            f.get("selector", ""),
            f.get("selector_type", "css"),
            f.get("attribute", "text"),
            f.get("clean_mode", "trim"),
        ]
        for f in filters
    ]


def on_engine_change(engine: str):
    """Seçilen motora göre ilgili gelişmiş ayar kutularını gösterir/gizler."""
    is_browser = engine in ("playwright", "selenium")
    is_api = engine == "scraperapi"
    return (
        gr.update(visible=is_browser),  # browser_group
        gr.update(visible=is_api),      # api_group
    )


def on_add_filter_row(table_data):
    filters = _table_to_filters(table_data)
    rows = _filters_to_table(filters) if filters else []
    rows.append(["", "", "css", "text", "trim"])
    return rows


def on_load_favorite(fav_name: str):
    if not fav_name:
        return [gr.update()] * 11 + ["Lütfen yüklenecek bir favori seçin."]
    fav = get_favorite(fav_name)
    if not fav:
        return [gr.update()] * 11 + [f"'{fav_name}' bulunamadı."]

    is_browser = fav["engine"] in ("playwright", "selenium")
    is_api = fav["engine"] == "scraperapi"

    return (
        fav["name"],
        fav["url"],
        fav["engine"],
        fav["item_selector"],
        fav["item_selector_type"],
        _filters_to_table(fav["filters"]),
        fav["pagination_selector"],
        fav["max_pages"],
        fav["delay_min"],
        fav["delay_max"],
        fav["max_retries"],
        gr.update(visible=is_browser),
        gr.update(visible=is_api),
        f"'{fav['name']}' favorisi yüklendi (Son güncelleme: {fav['updated_at']}).",
    )


def on_save_favorite(
    fav_name, url, engine, item_selector, item_selector_type,
    filters_table, pagination_selector, max_pages, delay_min, delay_max, max_retries
):
    try:
        filters = _table_to_filters(filters_table)
        if not url or not url.strip():
            raise ValueError("Hedef URL boş olamaz.")
        if not filters:
            raise ValueError("En az bir geçerli veri filtresi (Sütun Adı ve Seçici) girmelisiniz.")

        msg = save_favorite(
            name=fav_name,
            url=_clean_url(url),
            engine=engine,
            item_selector=item_selector or "",
            item_selector_type=item_selector_type or "css",
            filters=filters,
            pagination_selector=pagination_selector or "",
            max_pages=int(max_pages),
            delay_min=float(delay_min),
            delay_max=float(delay_max),
            max_retries=int(max_retries),
        )
        names = list_favorite_names()
        return gr.update(choices=names, value=fav_name.strip()), msg
    except Exception as exc:
        return gr.update(), f"Hata: {exc}"


def on_delete_favorite(fav_name: str):
    if not fav_name:
        return gr.update(), "Silmek için önce bir favori seçin."
    msg = delete_favorite(fav_name)
    names = list_favorite_names()
    next_val = names[0] if names else None
    return gr.update(choices=names, value=next_val), msg


def _execute_scrape_stream(
    url, engine, item_selector, item_selector_type, filters_table,
    pagination_selector, max_pages, delay_min, delay_max, max_retries,
    wait_selector, scroll_count, api_key, render_js, preview_only: bool
):
    """Taramayı arka plan iş parçacığında çalıştırıp canlı logları arayüze akıtır."""
    if not url or not url.strip():
        yield "Hata: Lütfen geçerli bir hedef URL girin.", pd.DataFrame(), []
        return

    filters = _table_to_filters(filters_table)
    if not filters:
        yield "Hata: En az bir geçerli veri filtresi tanımlamalısınız.", pd.DataFrame(), []
        return

    cfg = ScrapeJobConfig(
        url=_clean_url(url),
        engine=engine,
        filters=filters,
        item_selector=(item_selector or "").strip(),
        item_selector_type=item_selector_type or "css",
        pagination_selector="" if preview_only else (pagination_selector or "").strip(),
        max_pages=1 if preview_only else max(1, int(max_pages)),
        delay_min=0.0 if preview_only else float(delay_min),
        delay_max=0.0 if preview_only else float(delay_max),
        max_retries=1 if preview_only else max(1, int(max_retries)),
        wait_selector=(wait_selector or "").strip(),
        scroll_count=int(scroll_count or 0),
        api_key=(api_key or "").strip(),
        render_js=bool(render_js),
    )

    log_queue: queue.Queue = queue.Queue()
    result_box: Dict[str, Any] = {"records": [], "error": None}
    logs: List[str] = [
        "=== ÖNİZLEME TESTİ (Yalnızca 1. Sayfa) ===" if preview_only else "=== TARAMA BAŞLATILDI ==="
    ]

    def _log_callback(msg: str):
        log_queue.put(msg)

    def _worker():
        try:
            result_box["records"] = run_scrape_job(cfg, log_fn=_log_callback)
        except Exception as exc:
            result_box["error"] = str(exc)
            log_queue.put(f"KRİTİK HATA: {exc}")
        finally:
            log_queue.put(None)  # Bitiş sinyali

    thread = threading.Thread(target=_worker, daemon=True)
    thread.start()

    yield "\n".join(logs), pd.DataFrame(), []

    while True:
        try:
            item = log_queue.get(timeout=0.25)
            if item is None:
                break
            logs.append(item)
            yield "\n".join(logs), gr.update(), gr.update()
        except queue.Empty:
            if not thread.is_alive():
                break

    thread.join()
    records = result_box["records"]
    if preview_only and len(records) > 5:
        shown_records = records[:5]
        logs.append(f"Önizleme tamamlandı: Sayfada {len(records)} kayıt bulundu, ilk 5 örnek gösteriliyor.")
    else:
        shown_records = records
        logs.append(f"İşlem tamamlandı! Toplam çekilen kayıt sayısı: {len(records)}")

    df = pd.DataFrame(shown_records) if shown_records else pd.DataFrame()
    yield "\n".join(logs), df, records


def on_start_scrape(*args):
    yield from _execute_scrape_stream(*args, preview_only=False)


def on_preview_scrape(*args):
    yield from _execute_scrape_stream(*args, preview_only=True)


def on_export_file(records, fmt, prefix):
    try:
        path = export_to_file(records, fmt=fmt, filename_prefix=prefix)
        return path, f"Dosya oluşturuldu ve Google Drive'a kaydedildi: {path}"
    except Exception as exc:
        return None, f"Dışa aktarma hatası: {exc}"


def on_export_mysql(records, host, port, user, password, database, table_name, if_exists):
    try:
        msg = export_to_mysql(
            records=records,
            host=host,
            port=int(port),
            user=user,
            password=password,
            database=database,
            table_name=table_name,
            if_exists=if_exists,
        )
        return msg
    except Exception as exc:
        return f"MySQL aktarım hatası: {exc}"


def build_ui() -> gr.Blocks:
    initial_favs = list_favorite_names()

    with gr.Blocks(title="Web Scraper Studio") as demo:
        records_state = gr.State([])

        gr.Markdown("# Web Scraper Studio\nÇoklu motor destekli, favori şablonlu ve filtre tabanlı web kazıma aracı.")

        with gr.Tabs():
            # ==================== SEKME 1: TARAMA VE FAVORİLER ====================
            with gr.Tab("1. Tarama & Favori Siteler"):
                with gr.Row():
                    fav_dropdown = gr.Dropdown(
                        label="Kayıtlı Favori Sitelerim",
                        choices=initial_favs,
                        value=initial_favs[0] if initial_favs else None,
                        scale=3,
                    )
                    load_fav_btn = gr.Button("Favoriyi Yükle", variant="secondary", scale=1)
                    del_fav_btn = gr.Button("Favoriyi Sil", variant="stop", scale=1)

                with gr.Row():
                    fav_name_input = gr.Textbox(
                        label="Favori Adı (Kaydetmek / Güncellemek için)",
                        value="BooksToScrape Test",
                        placeholder="Örn: E-Ticaret Fiyat Takibi",
                        scale=3,
                    )
                    save_fav_btn = gr.Button("Mevcut Ayarları Favorilere Kaydet", variant="primary", scale=2)

                fav_status = gr.Markdown("")

                gr.Markdown("### Hedef Site ve Kazıma Motoru")
                with gr.Row():
                    url_input = gr.Textbox(
                        label="Hedef URL",
                        value="https://books.toscrape.com/",
                        placeholder="https://ornek-site.com/urunler",
                        scale=3,
                    )
                    engine_dropdown = gr.Dropdown(
                        label="Scraping Motoru (Ekol)",
                        choices=ENGINE_CHOICES,
                        value="bs4",
                        scale=2,
                    )

                with gr.Row():
                    item_selector_input = gr.Textbox(
                        label="Kapsayıcı Kart Seçicisi (Opsiyonel - her ürün/haber kutusu)",
                        value="article.product_pod",
                        placeholder="Örn: article.product_pod veya div.item-card",
                        scale=3,
                    )
                    item_selector_type = gr.Radio(
                        label="Kapsayıcı Tipi",
                        choices=["css", "xpath"],
                        value="css",
                        scale=1,
                    )

                # Dinamik motor ayarları (Playwright / Selenium seçilince açılır)
                with gr.Group(visible=False) as browser_group:
                    gr.Markdown("**Tarayıcı Otomasyonu Ayarları (JS & Dinamik İçerik)**")
                    with gr.Row():
                        wait_selector_input = gr.Textbox(
                            label="Beklenecek CSS Seçicisi (Opsiyonel)",
                            placeholder="Örn: .product-list-loaded",
                        )
                        scroll_count_input = gr.Slider(
                            label="Sonsuz Kaydırma (Scroll) Sayısı",
                            minimum=0, maximum=20, step=1, value=0,
                        )

                # ScraperAPI ayarları (ScraperAPI seçilince açılır)
                with gr.Group(visible=False) as api_group:
                    gr.Markdown("**ScraperAPI Ayarları**")
                    with gr.Row():
                        api_key_input = gr.Textbox(
                            label="ScraperAPI Anahtarı",
                            type="password",
                            placeholder="API key buraya...",
                        )
                        render_js_checkbox = gr.Checkbox(
                            label="JavaScript İşle (render=true)",
                            value=True,
                        )

                gr.Markdown("### Veri Filtreleri (Çekilecek Sütunlar)")
                filters_df = gr.Dataframe(
                    headers=FILTER_HEADERS,
                    value=DEFAULT_FILTERS,
                    datatype=["str", "str", "str", "str", "str"],
                    row_count=(3, "dynamic"),
                    col_count=(5, "fixed"),
                    interactive=True,
                    label="Hücrelere tıklayarak filtre düzenleyebilir veya yeni satır ekleyebilirsiniz.",
                )
                add_row_btn = gr.Button("+ Yeni Filtre Satırı Ekle", size="sm")

                with gr.Accordion("Sayfalama (Pagination), Hız Sınırlama ve Hata Yönetimi", open=False):
                    with gr.Row():
                        pagination_input = gr.Textbox(
                            label="'Sonraki Sayfa' Seçicisi (CSS veya XPath)",
                            value="li.next a",
                            placeholder="Örn: li.next a veya //a[@rel='next']",
                            scale=3,
                        )
                        max_pages_input = gr.Number(
                            label="Maksimum Sayfa Sayısı",
                            value=2, precision=0, minimum=1, scale=1,
                        )
                    with gr.Row():
                        delay_min_input = gr.Number(label="Min Bekleme (sn)", value=0.5, minimum=0.0)
                        delay_max_input = gr.Number(label="Max Bekleme (sn)", value=1.5, minimum=0.0)
                        max_retries_input = gr.Number(label="Hata Tekrar Deneme", value=3, precision=0, minimum=1)

                with gr.Row():
                    preview_btn = gr.Button("Hızlı Önizleme (İlk Sayfa - 5 Kayıt)", variant="secondary")
                    scrape_btn = gr.Button("Taramayı Başlat", variant="primary")

                live_logs = gr.Textbox(
                    label="Canlı İşlem Logları",
                    lines=8,
                    max_lines=15,
                    interactive=False,
                )
                live_preview_table = gr.Dataframe(
                    label="Çekilen Veriler (Anlık Tablo)",
                    interactive=False,
                )

            # ==================== SEKME 2: DIŞA AKTARMA ====================
            with gr.Tab("2. Dışa Aktarma (CSV / Excel / JSON / MySQL)"):
                gr.Markdown("### Dosya Olarak Dışa Aktar (Drive'a Kaydet ve İndir)")
                with gr.Row():
                    export_fmt = gr.Radio(
                        label="Dosya Biçimi",
                        choices=[("Excel (.xlsx)", "excel"), ("CSV (.csv)", "csv"), ("JSON (.json)", "json")],
                        value="excel",
                    )
                    export_prefix = gr.Textbox(
                        label="Dosya Adı Ön Eki",
                        value="kazinan_veriler",
                    )
                export_btn = gr.Button("Dosyayı Oluştur", variant="primary")
                export_status = gr.Markdown("")
                download_file = gr.File(label="İndirilebilir Dosya")

                gr.Markdown("---\n### Doğrudan MySQL Veritabanına Aktar")
                with gr.Row():
                    mysql_host = gr.Textbox(label="MySQL Host", placeholder="örn: 127.0.0.1 veya db.sunucu.com")
                    mysql_port = gr.Number(label="Port", value=3306, precision=0)
                    mysql_db = gr.Textbox(label="Veritabanı Adı", placeholder="scraper_db")
                with gr.Row():
                    mysql_user = gr.Textbox(label="Kullanıcı Adı")
                    mysql_pass = gr.Textbox(label="Şifre", type="password")
                    mysql_table = gr.Textbox(label="Hedef Tablo Adı", value="scraped_items")
                    mysql_mode = gr.Radio(
                        label="Tablo Varsa",
                        choices=["append", "replace"],
                        value="append",
                    )
                mysql_btn = gr.Button("MySQL'e Aktar", variant="secondary")
                mysql_status = gr.Markdown("")

            # ==================== SEKME 3: REHBER ====================
            with gr.Tab("3. Hızlı Filtre Rehberi"):
                gr.Markdown("""
### Veri Filtresi Sütunları Nasıl Doldurulur?
* **Sütun Adı:** Çıktı tablosunda görünecek başlık (örn. `Ürün Adı`, `Fiyat`, `Görsel`).
* **Seçici:** Tarayıcıda sağ tık → *İncele (Inspect)* ile aldığınız CSS (örn. `h2.title`, `.price`) veya XPath (örn. `.//span[@class='price']`) ifadesi.
* **Tip:** `css` veya `xpath`.
* **Özellik:** Metin çekmek için `text`; bağlantı için `href`; resim adresi için `src`; başlık niteliği için `title`.
* **Temizleme Kuralı:**
  * `trim`: Gereksiz boşlukları ve satır atlamalarını temizler.
  * `number`: Para birimi ve metinleri atıp saf sayıya çevirir (`1.499,90 TL` → `1499.90`).
  * `lower` / `upper`: Tüm metni küçük/büyük harfe çevirir.
  * `none`: Ham metni dokunmadan bırakır.

### Hangi Motoru Ne Zaman Seçmelisiniz?
* **Requests + BeautifulSoup:** Statik sitelerde en hızlı ve en hafif başlangıç noktası.
* **Scrapy:** Çok sayfalı statik listeleri yüksek hızda taramak için.
* **Playwright / Selenium:** Verileri JavaScript ile sonradan yükleyen veya aşağı kaydırınca açılan (infinite scroll) siteler için.
* **ScraperAPI:** Cloudflare, yoğun IP engeli veya CAPTCHA çıkaran zorlu siteler için.
                """)

        # ==================== OLAY BAĞLANTILARI ====================
        engine_dropdown.change(
            fn=on_engine_change,
            inputs=[engine_dropdown],
            outputs=[browser_group, api_group],
        )

        add_row_btn.click(fn=on_add_filter_row, inputs=[filters_df], outputs=[filters_df])

        load_fav_btn.click(
            fn=on_load_favorite,
            inputs=[fav_dropdown],
            outputs=[
                fav_name_input, url_input, engine_dropdown,
                item_selector_input, item_selector_type, filters_df,
                pagination_input, max_pages_input, delay_min_input,
                delay_max_input, max_retries_input,
                browser_group, api_group, fav_status,
            ],
        )

        save_fav_btn.click(
            fn=on_save_favorite,
            inputs=[
                fav_name_input, url_input, engine_dropdown,
                item_selector_input, item_selector_type, filters_df,
                pagination_input, max_pages_input, delay_min_input,
                delay_max_input, max_retries_input,
            ],
            outputs=[fav_dropdown, fav_status],
        )

        del_fav_btn.click(
            fn=on_delete_favorite,
            inputs=[fav_dropdown],
            outputs=[fav_dropdown, fav_status],
        )

        scrape_inputs = [
            url_input, engine_dropdown, item_selector_input, item_selector_type,
            filters_df, pagination_input, max_pages_input, delay_min_input,
            delay_max_input, max_retries_input, wait_selector_input,
            scroll_count_input, api_key_input, render_js_checkbox,
        ]

        preview_btn.click(
            fn=on_preview_scrape,
            inputs=scrape_inputs,
            outputs=[live_logs, live_preview_table, records_state],
        )

        scrape_btn.click(
            fn=on_start_scrape,
            inputs=scrape_inputs,
            outputs=[live_logs, live_preview_table, records_state],
        )

        export_btn.click(
            fn=on_export_file,
            inputs=[records_state, export_fmt, export_prefix],
            outputs=[download_file, export_status],
        )

        mysql_btn.click(
            fn=on_export_mysql,
            inputs=[
                records_state, mysql_host, mysql_port, mysql_user,
                mysql_pass, mysql_db, mysql_table, mysql_mode,
            ],
            outputs=[mysql_status],
        )

    return demo


if __name__ == "__main__":
    app = build_ui()
    app.launch(share=True)
